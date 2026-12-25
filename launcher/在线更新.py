# -*- coding: utf-8 -*-
"""在线更新核心：清单解析、版本比较、下载校验、安全解压与替换脚本。

本模块保持无界面、无业务依赖（只用标准库）：控制器负责调度与回调，
`发版.py` 复用 `make_manifest` 生成上传清单。协议对齐
`Simiely/app-releases` 的 schema 2：`video-launcher/latest.json`。
"""
import datetime
import hashlib
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import zipfile

APP_ID = "video-launcher"
CHANNEL = "stable"
PLATFORM = "windows-x86_64"
SCHEMA = 2
EXE_NAME = "ComfyUI启动器.exe"

RELEASE_URL = "https://github.com/Simiely/video-upscale-deploy/releases"
MANIFEST_URL = ("https://raw.githubusercontent.com/Simiely/app-releases/"
                "main/video-launcher/latest.json")
MANIFEST_MIRRORS = (
    "https://cdn.jsdelivr.net/gh/Simiely/app-releases@main/video-launcher/latest.json",
)
DOWNLOAD_MIRRORS = (
    "https://ghproxy.net/",
    "https://ghfast.top/",
    "https://gh-proxy.com/",
)
# v1.13.0 的 apply() 会把 PyInstaller 内部环境变量传给新 exe，导致替换后启动即退并回滚；
# 因此自动更新只对 v1.13.1 及以上开放，v1.13.0 需手动下载一次修复版。
MIN_AUTO_UPDATE_VERSION = "1.13.1"

TIMEOUT = 15
MAX_MANIFEST_BYTES = 256 * 1024
MAX_PACKAGE_BYTES = 200 * 1024 * 1024
MAX_UNZIPPED_BYTES = 300 * 1024 * 1024

_VERSION_RE = re.compile(r"^\d+(?:\.\d+)*$")
_SHA_RE = re.compile(r"^[0-9a-fA-F]{64}$")


class UpdateError(Exception):
    """更新流程中可向用户解释的错误。"""


class UpdateCancelled(UpdateError):
    """用户取消下载。"""


# ================================================================ 版本与校验
def normalize_version(text):
    """去掉 v 前缀并验证纯数字点分版本；非法就抛 UpdateError。"""
    raw = str(text or "").strip()
    if raw[:1] in ("v", "V"):
        raw = raw[1:]
    if not raw or not _VERSION_RE.match(raw):
        raise UpdateError("版本号格式非法：%r" % (text,))
    return raw


def version_parts(text):
    return tuple(int(part) for part in normalize_version(text).split("."))


def is_newer(remote, local):
    """远端版本是否严格大于本地；缺位补 0（1.13 == 1.13.0）。"""
    a, b = version_parts(remote), version_parts(local)
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


def _https_url(value, field):
    text = str(value or "").strip()
    parts = urllib.parse.urlparse(text)
    if parts.scheme != "https" or not parts.netloc:
        raise UpdateError("%s 必须是 https 地址" % field)
    return text


def _clean_mirrors(values):
    out = []
    if not isinstance(values, (list, tuple)):
        return out
    for item in values:
        try:
            url = _https_url(item, "mirrors")
        except UpdateError:
            continue
        if url not in out:
            out.append(url)
    return out[:5]


def _check_sha(value):
    sha = str(value or "").strip().lower()
    if not _SHA_RE.match(sha):
        raise UpdateError("更新清单缺少合法的 sha256")
    return sha


def _check_size(value):
    if isinstance(value, bool) or not isinstance(value, int):
        raise UpdateError("更新清单的 size 必须是整数")
    if value <= 0 or value > MAX_PACKAGE_BYTES:
        raise UpdateError("更新包大小超出允许范围：%s" % value)
    return value


def _pick_asset(data):
    """取 windows-x86_64 平台条目；缺 platforms 时兼容 schema 2 的 assets 列表。"""
    platforms = data.get("platforms")
    if isinstance(platforms, dict) and isinstance(platforms.get(PLATFORM), dict):
        return platforms[PLATFORM]
    assets = data.get("assets")
    if isinstance(assets, list):
        for item in assets:
            if not isinstance(item, dict):
                continue
            if item.get("platform") == PLATFORM or item.get("name") == PLATFORM:
                return item
    raise UpdateError("更新清单没有 %s 平台条目" % PLATFORM)


def _parse_revoked(data, target):
    revoked = data.get("revoked") or []
    if not isinstance(revoked, list):
        raise UpdateError("更新清单的 revoked 必须是数组")
    clean = []
    for item in revoked:
        try:
            clean.append(normalize_version(item))
        except UpdateError:
            continue
    if target in clean:
        raise UpdateError("版本 v%s 已被发布方撤回" % target)
    return clean


def parse_manifest(payload, expected_app=APP_ID):
    """解析并校验 schema 2 清单，返回扁平化的 dict。"""
    if isinstance(payload, dict):
        data = payload
    else:
        raw = payload.encode("utf-8") if isinstance(payload, str) else bytes(payload)
        if len(raw) > MAX_MANIFEST_BYTES:
            raise UpdateError("更新清单过大")
        try:
            data = json.loads(raw.decode("utf-8-sig"))
        except Exception as exc:
            raise UpdateError("更新清单不是合法 JSON：%s" % exc) from exc
    if not isinstance(data, dict):
        raise UpdateError("更新清单格式错误")
    schema = data.get("schema")
    if schema not in (1, 2):
        raise UpdateError("不支持的更新清单版本：%r" % (schema,))
    app = str(data.get("app") or "")
    if app != expected_app:
        raise UpdateError("更新清单应用标识不匹配：%r" % app)
    channel = str(data.get("channel") or CHANNEL)
    if channel != CHANNEL:
        raise UpdateError("仅支持 %s 渠道，清单渠道为 %s" % (CHANNEL, channel))

    version = normalize_version(data.get("version"))
    min_version = data.get("min_version")
    min_version = normalize_version(min_version) if min_version else ""
    rollout = data.get("rollout", 100)
    if isinstance(rollout, bool) or not isinstance(rollout, int) or not 0 <= rollout <= 100:
        raise UpdateError("更新清单 rollout 必须是 0-100 的整数")
    revoked = _parse_revoked(data, version)

    asset = _pick_asset(data)
    url = _https_url(asset.get("url"), "更新包 url")
    size = _check_size(asset.get("size"))
    sha256 = _check_sha(asset.get("sha256"))
    return {
        "schema": schema,
        "app": app,
        "channel": channel,
        "version": version,
        "min_version": min_version,
        "rollout": rollout,
        "revoked": revoked,
        "notes": str(data.get("notes") or ""),
        "pub_date": str(data.get("pub_date") or ""),
        "released_at": str(data.get("released_at") or ""),
        "variant": str(asset.get("variant") or ""),
        "url": url,
        "size": size,
        "sha256": sha256,
        "mirrors": _clean_mirrors(asset.get("mirrors")),
    }


def in_rollout(version, rollout, seed=""):
    """灰度判定：同一版本 + 同一 seed 结果稳定，默认 rollout=100 全量。"""
    if rollout >= 100:
        return True
    if rollout <= 0:
        return False
    digest = hashlib.sha256(("%s:%s" % (normalize_version(version), seed)).encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big") % 100 < rollout


# ================================================================ 网络
def _opener(proxy=""):
    handlers = []
    if proxy:
        handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    else:
        handlers.append(urllib.request.ProxyHandler({}))
    handlers.append(urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    return urllib.request.build_opener(*handlers)


def _request(url, timeout=TIMEOUT, proxy=""):
    """打开 URL；测试可替换本函数。"""
    req = urllib.request.Request(url, headers={
        "User-Agent": "ComfyUILauncher/1.0",
        "Accept": "application/json, application/octet-stream;q=0.9, */*;q=0.8",
    })
    return _opener(proxy).open(req, timeout=timeout)


def _cache_bust(url):
    parts = urllib.parse.urlsplit(url)
    query = urllib.parse.parse_qsl(parts.query)
    query.append(("t", str(int(time.time() * 1000))))
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path,
                                    urllib.parse.urlencode(query), parts.fragment))


def manifest_urls(override=""):
    """清单地址：环境变量可覆盖（必须是 https）；否则 raw 主源 + jsDelivr 兜底。"""
    urls = [override] if override else [MANIFEST_URL] + list(MANIFEST_MIRRORS)
    return [_https_url(u, "清单地址") for u in urls]


def _read_manifest(url, timeout, proxy):
    with _request(_cache_bust(url), timeout=timeout, proxy=proxy) as resp:
        raw = resp.read(MAX_MANIFEST_BYTES + 1)
    if len(raw) > MAX_MANIFEST_BYTES:
        raise UpdateError("更新清单过大")
    return raw


def fetch_manifest(urls=None, timeout=TIMEOUT, proxy=""):
    """依次尝试清单地址；返回 parse_manifest 的结果并带 source_url。"""
    if urls is None:
        urls = manifest_urls()
    elif isinstance(urls, str):
        urls = [urls]
    last = "无可用清单地址"
    for url in urls:
        _https_url(url, "清单地址")
        try:
            info = parse_manifest(_read_manifest(url, timeout, proxy))
            info["source_url"] = url
            return info
        except UpdateError as exc:
            last = "%s：%s" % (urllib.parse.urlparse(url).netloc, exc)
        except Exception as exc:
            last = "%s：%s" % (urllib.parse.urlparse(url).netloc, exc)
    raise UpdateError("拉取更新清单失败：%s" % last)


def _candidate_urls(info):
    out = []
    for url in [info.get("url")] + list(info.get("mirrors") or []):
        try:
            clean = _https_url(url, "下载地址")
        except UpdateError:
            continue
        if clean not in out:
            out.append(clean)
    return out[:6]


def _remove_quiet(path):
    try:
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)
        elif os.path.exists(path):
            os.remove(path)
    except OSError:
        pass


def _download_one(url, dest, expected_size, progress, cancelled, timeout, proxy):
    host = urllib.parse.urlparse(url).netloc
    os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
    try:
        with _request(url, timeout=timeout, proxy=proxy) as resp:
            hint = 0
            headers = getattr(resp, "headers", None)
            if headers is not None:
                try:
                    hint = int(headers.get("Content-Length") or 0)
                except (TypeError, ValueError):
                    hint = 0
            total = expected_size or hint
            if progress:
                progress(0, total)
            h = hashlib.sha256()
            got = 0
            with open(dest, "wb") as fh:
                while True:
                    if cancelled and cancelled():
                        raise UpdateCancelled("已取消下载")
                    chunk = resp.read(64 * 1024)
                    if not chunk:
                        break
                    fh.write(chunk)
                    h.update(chunk)
                    got += len(chunk)
                    if got > MAX_PACKAGE_BYTES or (expected_size and got > expected_size):
                        raise UpdateError("更新包超过预期大小")
                    if progress:
                        progress(got, total)
            if cancelled and cancelled():
                raise UpdateCancelled("已取消下载")
            if got <= 0:
                raise UpdateError("下载内容为空")
            return got, h.hexdigest()
    except UpdateCancelled:
        _remove_quiet(dest)
        raise
    except UpdateError:
        _remove_quiet(dest)
        raise
    except Exception as exc:
        _remove_quiet(dest)
        raise UpdateError("%s：%s" % (host, exc)) from exc


def download_package(info, dest_path, progress=None, cancelled=None,
                     timeout=30, proxy=""):
    """下载更新包并严格校验 size / sha256；镜像失败自动换下一个。"""
    urls = _candidate_urls(info)
    if not urls:
        raise UpdateError("更新清单没有可用的 https 下载地址")
    expected_size = _check_size(info.get("size"))
    expected_sha = _check_sha(info.get("sha256"))
    last = "无可用下载地址"
    for url in urls:
        if cancelled and cancelled():
            raise UpdateCancelled("已取消下载")
        try:
            size, sha = _download_one(url, dest_path, expected_size,
                                      progress=progress, cancelled=cancelled,
                                      timeout=timeout, proxy=proxy)
            if size != expected_size:
                raise UpdateError("大小不符（%d ≠ %d）" % (size, expected_size))
            if sha.lower() != expected_sha:
                raise UpdateError("sha256 校验失败")
            return dest_path, size, sha
        except UpdateCancelled:
            raise
        except UpdateError as exc:
            last = "%s：%s" % (urllib.parse.urlparse(url).netloc, exc)
            _remove_quiet(dest_path)
    raise UpdateError("下载更新包失败：%s" % last)


# ================================================================ 解压与暂存
def _safe_member(name, dest):
    norm = name.replace("\\", "/")
    if norm.startswith("/") or re.match(r"^[A-Za-z]:", norm):
        raise UpdateError("更新包含绝对路径：%s" % name)
    parts = [p for p in norm.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise UpdateError("更新包含越界路径：%s" % name)
    target = os.path.abspath(os.path.join(dest, *parts))
    base = os.path.abspath(dest)
    if os.path.commonpath([base, target]) != base:
        raise UpdateError("更新包路径越界：%s" % name)
    return target


def _is_symlink(info):
    mode = (getattr(info, "external_attr", 0) >> 16) & 0o170000
    return mode == 0o120000


def extract_zip(zip_path, dest_dir):
    """防 zip-slip / 符号链接 / 解压炸弹的保守解压。"""
    os.makedirs(dest_dir, exist_ok=True)
    total = 0
    try:
        zf = zipfile.ZipFile(zip_path)
    except Exception as exc:
        raise UpdateError("更新包不是合法 zip：%s" % exc) from exc
    with zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            if _is_symlink(info):
                raise UpdateError("更新包含符号链接：%s" % info.filename)
            if info.flag_bits & 0x1:
                raise UpdateError("不支持加密的更新包")
            target = _safe_member(info.filename, dest_dir)
            if info.file_size > MAX_UNZIPPED_BYTES or total + info.file_size > MAX_UNZIPPED_BYTES:
                raise UpdateError("更新包解压后过大")
            os.makedirs(os.path.dirname(target), exist_ok=True)
            try:
                with zf.open(info) as src, open(target, "wb") as dst:
                    while True:
                        chunk = src.read(64 * 1024)
                        if not chunk:
                            break
                        dst.write(chunk)
                        total += len(chunk)
                        if total > MAX_UNZIPPED_BYTES:
                            raise UpdateError("更新包解压后过大")
            except UpdateError:
                raise
            except Exception as exc:
                raise UpdateError("解压失败：%s" % info.filename) from exc
    return total


def find_exe(root, exe_name=EXE_NAME):
    """在解压目录里找目标 exe（根目录优先，兼容一层文件夹）。"""
    direct = os.path.join(root, exe_name)
    if os.path.isfile(direct):
        return direct
    best = ""
    for dirpath, dirnames, filenames in os.walk(root):
        depth = os.path.relpath(dirpath, root).count(os.sep)
        if depth > 2:
            dirnames[:] = []
            continue
        if exe_name in filenames:
            cand = os.path.join(dirpath, exe_name)
            if not best or len(cand) < len(best):
                best = cand
    return best


def prepare_staging(zip_path, workdir, exe_name=EXE_NAME):
    """解压并整理成 staging/<EXE_NAME> 单一文件；返回 staging 里的 exe 路径。"""
    staging = os.path.join(workdir, "staging")
    extract_dir = os.path.join(workdir, "extract")
    _remove_quiet(staging)
    _remove_quiet(extract_dir)
    try:
        extract_zip(zip_path, extract_dir)
        found = find_exe(extract_dir, exe_name)
        if not found:
            raise UpdateError("更新包里缺少 %s" % exe_name)
        if os.path.getsize(found) <= 0:
            raise UpdateError("更新包里的 %s 是空文件" % exe_name)
        os.makedirs(staging, exist_ok=True)
        target = os.path.join(staging, exe_name)
        shutil.move(found, target)
        return target
    finally:
        _remove_quiet(extract_dir)


def ensure_update_dir(app_dir):
    """确认程序目录可写（要原地替换 exe）；不可写时在下载前就失败。"""
    workdir = os.path.join(app_dir, "update")
    probe = os.path.join(workdir, ".write-probe")
    try:
        os.makedirs(workdir, exist_ok=True)
        with open(probe, "w", encoding="utf-8") as fh:
            fh.write("ok")
        os.remove(probe)
    except Exception as exc:
        raise UpdateError("程序目录不可写（可能装在 Program Files）：%s" % exc) from exc
    return workdir


# ================================================================ 替换脚本
_APPLY_SCRIPT = r"""# 由 ComfyUI 启动器生成（每次更新重写）
# 顺序：等旧进程退出 → 换单文件 exe → 启动自检 → 失败回滚
$ErrorActionPreference = 'Stop'
$AppDir = __APP_DIR__
$Staging = __STAGING__
$OldPid = __OLD_PID__
$Version = __VERSION__
$ExeName = __EXE_NAME__
$Exe = Join-Path $AppDir $ExeName
$ExeOld = Join-Path $AppDir ($ExeName + '.old')
$LogDir = Join-Path $AppDir 'update'
$LogFile = Join-Path $LogDir 'apply.log'

function Write-Log([string]$msg) {
    try {
        Add-Content -LiteralPath $LogFile -Encoding UTF8 -Value (
            "[{0}] {1}" -f (Get-Date).ToString('yyyy-MM-dd HH:mm:ss'), $msg)
    } catch { }
}

function Clear-Temp {
    Remove-Item -LiteralPath $Staging -Recurse -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath (Join-Path $LogDir 'update.zip') -Force -ErrorAction SilentlyContinue
}

function Undo-Update {
    if ($script:newPlaced) {
        if (Test-Path $Exe) { Remove-Item -LiteralPath $Exe -Force -ErrorAction SilentlyContinue }
    }
    if (Test-Path $ExeOld) { Rename-Item -LiteralPath $ExeOld -NewName $ExeName }
}

$newPlaced = $false
$mutex = New-Object System.Threading.Mutex($false, 'Local\ComfyUILauncher.UpdateApply')
$locked = $false
try { $locked = $mutex.WaitOne(30000) } catch [System.Threading.AbandonedMutexException] { $locked = $true }
if (-not $locked) { Write-Log '另一个更新进程还没结束，本次放弃（文件未改动）'; exit 2 }
Write-Log ("开始更新到 {0}：{1}" -f $Version, $AppDir)

# 1) 等旧进程退出。单文件 exe 还有引导父进程，退出后可能短暂占锁；
#    下面的独占打开重试会兜住父进程释放。
$deadline = (Get-Date).AddSeconds(30)
while ((Get-Date) -lt $deadline) {
    if (-not (Get-Process -Id $OldPid -ErrorAction SilentlyContinue)) { break }
    Start-Sleep -Milliseconds 200
}
if (Get-Process -Id $OldPid -ErrorAction SilentlyContinue) {
    Write-Log ('旧进程 {0} 30 秒内没退出，放弃（文件未改动）' -f $OldPid)
    Clear-Temp
    exit 3
}

# 2) exe 能被独占打开 = 没有别的实例还占着它
$deadline = (Get-Date).AddSeconds(15)
while ($true) {
    try {
        $fs = [System.IO.File]::Open($Exe, 'Open', 'ReadWrite', 'None')
        $fs.Close()
        break
    } catch {
        if ((Get-Date) -gt $deadline) {
            Write-Log 'exe 仍被占用（可能还有另一份实例在跑），放弃（文件未改动）'
            Clear-Temp
            exit 4
        }
        Start-Sleep -Milliseconds 250
    }
}

# 3) 清掉上次中断留下的 .old
if (Test-Path $ExeOld) { Remove-Item -LiteralPath $ExeOld -Force }

# 4) 旧文件改名、新文件就位（同一分区内 rename，不搬数据）
try {
    Rename-Item -LiteralPath $Exe -NewName ($ExeName + '.old')
    Move-Item -LiteralPath (Join-Path $Staging $ExeName) -Destination $Exe
    $script:newPlaced = $true
} catch {
    Write-Log ('换文件失败：{0}' -f $_.Exception.Message)
    Undo-Update
    Start-Process -FilePath $Exe -WorkingDirectory $AppDir -ErrorAction SilentlyContinue | Out-Null
    Clear-Temp
    exit 5
}

# 5) 启动并观察 1.5s：新版起不来就回滚，别让用户既没新版也没旧版
try {
    $proc = Start-Process -FilePath $Exe -WorkingDirectory $AppDir -PassThru
} catch {
    Write-Log ('新版本无法启动：{0}，回滚' -f $_.Exception.Message)
    Undo-Update
    Start-Process -FilePath $Exe -WorkingDirectory $AppDir -ErrorAction SilentlyContinue | Out-Null
    Clear-Temp
    exit 6
}
Start-Sleep -Milliseconds 1500
$proc.Refresh()
if ($proc.HasExited) {
    Write-Log ('新版本启动后立即退出（ExitCode={0}），回滚' -f $proc.ExitCode)
    Undo-Update
    Start-Process -FilePath $Exe -WorkingDirectory $AppDir -ErrorAction SilentlyContinue | Out-Null
    Clear-Temp
    exit 7
}

# 6) 成功：清掉旧文件、暂存目录与下载包
Remove-Item -LiteralPath $ExeOld -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath $Staging -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath (Join-Path $LogDir 'update.zip') -Force -ErrorAction SilentlyContinue
Write-Log ('更新完成：{0}，新进程 PID {1}' -f $Version, $proc.Id)
exit 0
"""


def _psq(text):
    return "'" + str(text).replace("'", "''") + "'"


def build_apply_script(app_dir, staging, pid, version, exe_name=EXE_NAME):
    """生成替换脚本正文（纯字符串，便于单测断言）。"""
    text = _APPLY_SCRIPT.replace("__APP_DIR__", _psq(app_dir))
    text = text.replace("__STAGING__", _psq(staging))
    text = text.replace("__VERSION__", _psq(version))
    text = text.replace("__EXE_NAME__", _psq(exe_name))
    return text.replace("__OLD_PID__", str(int(pid)))


def _apply_child_env(base=None):
    """剥离 PyInstaller 单文件内部环境变量后再拉起替换脚本。

    旧启动器本身是 frozen 子进程，环境里带着 `_PYI_ARCHIVE_FILE` /
    `_PYI_APPLICATION_HOME_DIR` 等内部变量；若原样传给 apply.ps1，脚本再
    Start-Process 的新 exe 会误以为自己是旧包的解包子进程，启动后直接
    报错退出（端到端演练实测：新版本 1.5s 内以 ExitCode=-1 退出并回滚）。
    """
    env = dict(os.environ if base is None else base)
    for key in list(env):
        if key.startswith("_PYI") or key in ("_MEIPASS", "_MEIPASS2"):
            env.pop(key, None)
    return env


def apply(app_dir, staging, pid, version, exe_name=EXE_NAME):
    """写替换脚本并拉起；调用方随后应退出本进程。返回脚本路径。"""
    script = os.path.join(app_dir, "update", "apply.ps1")
    os.makedirs(os.path.dirname(script), exist_ok=True)
    with open(script, "w", encoding="utf-8-sig", newline="\r\n") as fh:
        fh.write(build_apply_script(app_dir, staging, pid, version, exe_name))
    # 只能用 CREATE_NO_WINDOW，不能用 DETACHED_PROCESS（实测会静默不执行）。
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
         "-WindowStyle", "Hidden", "-File", script],
        cwd=app_dir, env=_apply_child_env(), creationflags=flags, close_fds=True)
    return script


def running_from_install():
    """是否打包安装态（有 exe 与 _MEIPASS）：源码运行不支持原地更新。"""
    return bool(getattr(sys, "frozen", False)) and bool(getattr(sys, "_MEIPASS", None))


# ================================================================ 清单生成
def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(4 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def make_manifest(version, zip_path, url, *, notes="", min_version=MIN_AUTO_UPDATE_VERSION,
                  pub_date=None, mirrors=None, rollout=100, revoked=None):
    """生成 schema 2 latest.json；发版与单测共用，避免手写清单字段漂移。"""
    ver = normalize_version(version)
    min_ver = normalize_version(min_version)
    zip_url = _https_url(url, "更新包 url")
    size = os.path.getsize(zip_path)
    if size <= 0 or size > MAX_PACKAGE_BYTES:
        raise UpdateError("更新包大小异常：%s" % size)
    sha = sha256_file(zip_path)
    if mirrors is None:
        mirror_urls = [m + zip_url for m in DOWNLOAD_MIRRORS]
    else:
        mirror_urls = _clean_mirrors(mirrors)
    now = datetime.datetime.now(datetime.timezone.utc)
    when = pub_date or now.strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "schema": SCHEMA,
        "app": APP_ID,
        "channel": CHANNEL,
        "version": ver,
        "min_version": min_ver,
        "rollout": int(rollout),
        "revoked": list(revoked or []),
        "notes": str(notes or ""),
        "released_at": now.strftime("%Y-%m-%d"),
        "pub_date": when,
        "platforms": {
            PLATFORM: {
                "variant": "onefile-zip",
                "url": zip_url,
                "size": size,
                "sha256": sha,
                "signature": "",
                "mirrors": mirror_urls,
            }
        },
        "assets": [{
            "name": os.path.basename(zip_path),
            "size": size,
            "sha256": sha,
            "url": zip_url,
        }],
    }


def manifest_text(data):
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"