# -*- coding: utf-8 -*-
"""部署下载与安装 —— 模型文件补下、代理探测、GitHub 镜像回退、ffmpeg 安装。

从原 部署下载.py 拆出（v1.12.0）：资源盘点/工作流同步在 部署资源.py；
本模块保留对外兼容门面，原 `部署下载.xxx` 的调用方式不变。
依赖单向：部署下载.py → 部署资源.py → 部署清单 / 运行时。
"""
import hashlib
import os
import shutil
import socket
import subprocess
import tempfile
import time
import zipfile

import 部署清单 as dl
from 运行时 import NO_WINDOW, human_size, workflow_library_dir, workflows_dir
from 部署资源 import (  # noqa: F401  （对外兼容：保留原部署下载模块的导出面）
    MODEL_FOLDERS, MODEL_FOLDER_ALIASES, SKIP_WORKFLOW_DIRS,
    auto_sync_workflows, deploy_inventory, ensure_workflow_dir,
    path_size, resolve_deploy_root, restore_workflows, workflow_files,
)


# ================================================================ 模型文件补下（P1/P2）
# 源优先级（2026-10-26 实测，同一文件 vae/minimax_h3_video_vae_int8_convrot.safetensors）：
#   · ModelScope 单连接 **15.4 MB/s**（国内 CDN）
#   · hf-mirror 单连接 **0.47 MB/s**，8 连接并行才 2.1 MB/s
#   · 本地 Clash 代理直连 huggingface 更差（0.56 MB/s / 4 连接 0.76 MB/s）
# 两家同一个模型的文件**字节数完全一致**（20970379616 / 1956193000 / 15687142551 /
# 605254808 / 2811065184 逐项核对过），所以可以按"先 ModelScope、失败再 hf-mirror"来下。
HF_ENDPOINT = (os.environ.get("HF_ENDPOINT") or "https://hf-mirror.com").rstrip("/")
MS_ENDPOINT = (os.environ.get("MS_ENDPOINT") or "https://modelscope.cn").rstrip("/")


def _curl_exe():
    """curl.exe 从 Win10 1803 起内置在 System32（curl.se 官方史已核）；优先用绝对路径。"""
    p = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "curl.exe")
    return p if os.path.isfile(p) else "curl.exe"


# ---------------------------------------------------------------- 代理自动探测（P1）
# 本机实测（common.ps1 注释，2026-09-24）：hf-mirror 直连 0.04 MB/s、走 Clash 3.07 MB/s（差 75 倍）。
# common.ps1 的 Get-HfProxy 依次试 7890 / 7891 / 10809 / 1080；这里同口径移植到 Python。
# 约定：HF_PROXY=none 强制直连，HF_PROXY=http://... 显式指定，未设置时自动探测。
PROXY_CANDIDATES = (
    ("127.0.0.1", 7890, "Clash"),
    ("127.0.0.1", 7891, "Clash 混合端口"),
    ("127.0.0.1", 10809, "v2rayN"),
    ("127.0.0.1", 1080, "SOCKS/通用"),
)


def detect_proxy(timeout=0.35):
    """探测本机常见代理端口，返回 (代理 URL, 名字)；都没有返回 ("", "")。"""
    for host, port, name in PROXY_CANDIDATES:
        try:
            with socket.create_connection((host, port), timeout):
                return "http://%s:%d" % (host, port), name
        except OSError:
            continue
    return "", ""


def effective_proxy():
    """下载用代理：HF_PROXY 显式优先，`none` = 强制直连，未设置则自动探测。

    只用于**外网下载**。探测 ComfyUI（127.0.0.1:8188）仍必须绕代理
    （Clash 会把本地地址也代理掉并返回 502），别把这里的结果用到 http_json 上。
    """
    env = (os.environ.get("HF_PROXY") or "").strip()
    if env.lower() == "none":
        return ""
    if env:
        return env
    return detect_proxy()[0]


# 国内 CDN：绕代理只会更慢，必须直连。其余源（hf-mirror / GitHub）反过来靠代理续命。
DIRECT_SOURCES = ("ModelScope",)


def proxy_for(source):
    """按下载源决定代理地址：国内 CDN 直连，其余源用探测到的代理。

    为什么要分治（2026-10-30 实测，同一 H3 扩散模型）：
      · ModelScope **8 段直连 98.4 MB/s**，经 Clash **只有 3.3 MB/s** —— 差 30 倍，
        20 GB 会从 3 分钟变成 1.7 小时；
      · hf-mirror 相反：直连 0.04~0.43 MB/s 还假死，走代理 3.07 MB/s。
    `HF_PROXY=http://…` 显式指定时对所有源生效（用户说了算），`none` 全部直连。
    """
    env = (os.environ.get("HF_PROXY") or "").strip()
    if env.lower() == "none":
        return ""
    if env:
        return env
    if source in DIRECT_SOURCES:
        return ""
    return detect_proxy()[0]


def proxy_hint():
    """启动日志用的一句话：代理是谁 / 没探测到。"""
    env = (os.environ.get("HF_PROXY") or "").strip()
    if env.lower() == "none":
        return "（HF_PROXY=none，强制全部直连）"
    if env:
        return "（HF_PROXY 指定，所有源都走它）"
    url, name = detect_proxy()
    if url:
        return "（自动探测：%s %s；ModelScope 仍直连）" % (name, url)
    return "（未探测到代理，全部直连）"


def hf_sources(repo, path):
    """按优先级给候选源：[(名字, url), ...]。

    `HF_SOURCE=ms|hf` 可强制走某一家（排查用）。
    """
    quoted = _url_quote(path)
    ms = "%s/api/v1/models/%s/repo?Revision=master&FilePath=%s" % (MS_ENDPOINT, repo, quoted)
    hf = "%s/%s/resolve/main/%s" % (HF_ENDPOINT, repo, quoted)
    force = (os.environ.get("HF_SOURCE") or "auto").strip().lower()
    if force == "ms":
        return [("ModelScope", ms)]
    if force == "hf":
        return [("hf-mirror", hf)]
    return [("ModelScope", ms), ("hf-mirror", hf)]


def _probe_total(url, timeout=12, proxy=""):
    """取文件总字节数：Range 0-0 读 Content-Range 的尾部。失败返回 0。

    不用 `curl -w`（本机实测带 `-w` 会假失败：exit 43 + http_code 000），只看响应头。
    探测也要跟着源的代理策略走：hf-mirror 直连可能十几秒都读不出响应头（见 proxy_for）。
    """
    cmd = [_curl_exe(), "-sL", "--fail", "-r", "0-0", "-D", "-",
           "--max-time", str(timeout), "-o", os.devnull]
    if proxy and proxy.lower() != "none":
        cmd += ["-x", proxy]
    cmd.append(url)
    try:
        r = subprocess.run(cmd,
                           capture_output=True, text=True, errors="replace",
                           creationflags=NO_WINDOW)
    except Exception:
        return 0
    total = 0
    for line in (r.stdout or "").splitlines():
        low = line.lower()
        if low.startswith("content-range:") and "/" in low:
            tail = low.rsplit("/", 1)[-1].strip()
            if tail.isdigit():
                total = int(tail)      # 多级重定向时取最后一个
    return total


def _dest_size(path):
    return os.path.getsize(path) if os.path.exists(path) else 0


def _check_existing(dest_path, expect, sha256):
    """已有目标文件时先判定能否直接跳过；坏残件改名隔离。"""
    if not (expect and os.path.exists(dest_path)):
        return None
    have = os.path.getsize(dest_path)
    if have == expect:
        if not sha256:
            return True, have, "已存在且大小达标，跳过"
        if _sha256_file(dest_path).lower() == sha256.lower():
            return True, have, "已存在且校验通过，跳过"
        _quarantine(dest_path)          # 大小对但校验不过 = 之前拼坏的残件，改名别再续传
    elif have > expect:
        _quarantine(dest_path)          # 比远端还大：续传只会越拼越坏
    return None


def _segment_count():
    try:
        return int(os.environ.get("HF_CONNECTIONS", "8") or 8)
    except ValueError:
        return 8


def _accept_downloaded(name, dest_path, size, msg, via, sha256):
    """下载完成后的 sha256 校验与结果组装。"""
    if not sha256:
        return True, size, "%s · %s · %s" % (name, msg, via)
    got = _sha256_file(dest_path)
    if got.lower() == sha256.lower():
        return True, size, "%s · %s · sha256 校验通过 · %s" % (name, msg, via)
    _quarantine(dest_path)
    return False, size, "%s · 校验失败（%s… ≠ %s…），已改名 .bad，请重下" % (
        name, got[:12], sha256[:12])


def hf_pull(repo, path, dest_path, expect=None, on_progress=None, sha256=None,
            registry=None):
    """补下单个文件，返回 (ok, 最终大小, 说明)。

    registry: 运行时的 ProcessRegistry；传入后每个 curl 子进程都会登记，
    启动器退出时统一按进程树清理（见 DeployController.shutdown）。

    实测选型（2026-10-26，同一文件 vs 本地 200M 宽带）：
      · 源：ModelScope 单连接 15 MB/s（峰值 50+）vs hf-mirror 0.43 MB/s —— 差 35 倍，**优先 ModelScope**；
      · 传输：大文件走**分段并行**（`HF_CONNECTIONS`，默认 8）。CDN 单连接会"先快后限速"
        （实测从 50 MB/s 掉到 11 MB/s），多连接能把每段的限速绕开；
      · 断点续传：已有单连接半成品就继续单连接补（不换源、不改分段，避免拼接坏文件）；
        分段下载的续传粒度是"每个 part 文件自己的大小"；
      · 代理：**按源分治**（`proxy_for`）—— ModelScope 直连、其余源才走探测到的代理。
        2026-10-30 实测：同一 20.97 GB 文件，ModelScope 经 Clash 只有 3.3 MB/s，
        直连才有 98 MB/s 量级；`HF_PROXY=…` 显式指定时对两个源都生效。
    """
    path = path.replace("\\", "/")
    dest_dir = os.path.dirname(dest_path)
    if dest_dir:
        os.makedirs(dest_dir, exist_ok=True)
    done = _check_existing(dest_path, expect, sha256)
    if done is not None:
        return done
    segments = _segment_count()

    last = "无可用下载源"
    for name, url in hf_sources(repo, path):
        if registry is not None and registry.closed:
            return False, _dest_size(dest_path), "已取消：启动器正在退出"
        proxy = proxy_for(name)          # 每个源各有各的代理策略，别拿一个值套到底
        via = ("经代理 %s" % proxy) if proxy else "直连"
        total = _probe_total(url, proxy=proxy)
        if registry is not None and registry.closed:
            return False, _dest_size(dest_path), "已取消：启动器正在退出"
        if not total:
            last = "%s 探测失败（文件不存在或无响应）" % name
            continue
        if expect and total != expect:
            last = "%s 大小不符：远端 %s ≠ 期望 %s" % (
                name, human_size(total), human_size(expect))
            continue
        if segments > 1 and total > 64 * 1024 * 1024:
            ok, size, msg = _parallel_download(url, dest_path, total, segments,
                                               on_progress, proxy, registry=registry)
        else:
            ok, size, msg = _curl_download(url, dest_path, total, on_progress, proxy,
                                           registry=registry)
        if registry is not None and registry.closed:
            return False, size, "已取消：启动器正在退出"
        if ok:
            return _accept_downloaded(name, dest_path, size, msg, via, sha256)
        last = "%s：%s" % (name, msg)
        if _dest_size(dest_path) > 0:
            return False, _dest_size(dest_path), last   # 已有半成品，别换源拼接
        if os.path.isdir(dest_path + ".parts"):
            break                                      # 分段有进度，也别换源
    return False, _dest_size(dest_path), last


def _build_segment_plan(base, total, segments, part_dir):
    """把 [base, total) 切成 N 段；剩余数据不足一段时返回 None。"""
    span = total - base
    seg = span // segments
    if seg <= 0:
        return None
    plan = []
    for i in range(segments):
        start = base + i * seg
        end = total - 1 if i == segments - 1 else (base + (i + 1) * seg - 1)
        plan.append((start, end, os.path.join(part_dir, "part%02d" % i)))
    return plan


def _plan_done_bytes(base, plan):
    n = base
    for start, end, part in plan:
        if os.path.exists(part):
            n += min(os.path.getsize(part), end - start + 1)
    return n


def _launch_segment(start, end, part, url, proxy, registry):
    """启动一段 Range curl；已下完跳过返回 None，registry 拒绝时也返回 None。"""
    got = os.path.getsize(part) if os.path.exists(part) else 0
    seg_len = end - start + 1
    if got > seg_len:                 # 超长残段：不能接着追加
        os.remove(part)
        got = 0
    if got == seg_len:
        return None
    cmd = [_curl_exe(), "-sL", "--fail",
           "--retry", "8", "--retry-delay", "5", "--retry-all-errors",
           "--connect-timeout", "30",
           "-r", "%d-%d" % (start + got, end), url]
    if proxy and proxy.lower() != "none":
        cmd += ["-x", proxy]
    fh = open(part, "ab")
    proc = subprocess.Popen(cmd, stdout=fh, stderr=subprocess.DEVNULL,
                            creationflags=NO_WINDOW)
    if registry is not None and not registry.add(proc):
        try:
            fh.close()
        except Exception:
            pass      # 句柄可能已被关闭；registry 已经清理了进程
        return None
    return proc, fh


def _wait_segments(procs, registry, on_progress, total, done_bytes):
    last = -1
    while ((registry is None or not registry.closed)
           and any(p.poll() is None for p, _f in procs)):
        time.sleep(1.0)
        cur = done_bytes()
        if on_progress and cur != last:
            last = cur
            try:
                on_progress(cur, total)
            except Exception:
                pass
    for _p, fh in procs:
        try:
            fh.close()
        except Exception:
            pass


def _merge_segments(dest_path, part_dir, plan, total):
    with open(dest_path, "ab") as out:
        for _s, _e, part in plan:
            with open(part, "rb") as f:
                shutil.copyfileobj(f, out, 1 << 20)
    size = os.path.getsize(dest_path)
    if size != total:
        return False, size, "合并后大小不符：%s / %s" % (human_size(size), human_size(total))
    shutil.rmtree(part_dir, ignore_errors=True)
    return True, size, "分段并行 %d 路 · 完成 %s" % (len(plan), human_size(size))


def _parallel_download(url, dest_path, total, segments, on_progress, proxy="",
                       registry=None):
    """分段并行下载：把 [已有字节, total) 切成 N 段，每段一个 curl Range，
    写 `<dest>.parts/partNN`，全部凑齐后顺序追加到目标文件。

    两个关键设计：
      · **续传粒度 = 每个 part 自己的大小**。curl 自带的 `-C -` 偏移是相对整份文件的，
        跟 `-r a-b` 的分段起点冲突，所以这里自己算偏移、用追加写（stdout → ab 文件句柄）。
      · **已有半成品能接着用**：dest 已存在 S 字节时，只对 [S, total) 切段，最后追加即可——
        这样"单连接爬到一半卡住"的文件也能直接转成分段并行收尾。
    """
    part_dir = dest_path + ".parts"
    os.makedirs(part_dir, exist_ok=True)
    base = _dest_size(dest_path)
    if base == total:
        return True, base, "完成 %s（已存在）" % human_size(base)
    if base > total:
        return False, base, "已有文件比远端大：%s / %s，请删除后重下" % (
            human_size(base), human_size(total))
    plan = _build_segment_plan(base, total, segments, part_dir)
    if plan is None:
        return False, base, "剩余数据太少，不值得分段"

    def done_bytes():
        return _plan_done_bytes(base, plan)

    if registry is not None and registry.closed:
        return False, base, "已取消：启动器正在退出"
    procs = []
    for start, end, part in plan:
        if registry is not None and registry.closed:
            break
        item = _launch_segment(start, end, part, url, proxy, registry)
        if item is not None:
            procs.append(item)
        elif registry is not None and registry.closed:
            break

    _wait_segments(procs, registry, on_progress, total, done_bytes)
    if registry is not None and registry.closed:
        return False, done_bytes(), "已取消：启动器正在退出"
    for start, end, part in plan:            # 段大小不对（服务器忽略 Range）就别往下走
        want = end - start + 1
        got = _dest_size(part)
        if got != want:
            return False, done_bytes(), "分段不完整（%s：%d/%d B）" % (
                os.path.basename(part), got, want)
    return _merge_segments(dest_path, part_dir, plan, total)


def _sha256_file(path):
    """整文件 sha256。20 GB 全量哈希约 1 分钟（本地 NVMe 实测 ~350 MB/s），只在下载完成后跑一次。"""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(4 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _quarantine(path):
    """校验失败的残件改名，别让它被下次"续传"当成正常前缀接着拼。"""
    try:
        os.replace(path, path + ".bad")
    except OSError:
        pass


def _curl_cmd(url, dest_path, proxy):
    cmd = [_curl_exe(), "-L", "--fail", "-sS", "-C", "-",
           "--retry", "8", "--retry-delay", "5", "--retry-all-errors",
           "--connect-timeout", "30", "--max-time", "7200", "-o", dest_path]
    if proxy and proxy.lower() != "none":
        cmd += ["-x", proxy]
    cmd.append(url)
    return cmd


def _wait_curl(proc, dest_path, total, on_progress, registry):
    last = -1
    while proc.poll() is None and (registry is None or not registry.closed):
        time.sleep(1.0)
        cur = _dest_size(dest_path)
        if on_progress and cur != last:
            last = cur
            try:
                on_progress(cur, total)
            except Exception:
                pass                       # 进度回调坏了不能拖垮下载


def _close_quiet(stream):
    try:
        stream.close()
    except Exception:
        pass      # 管道可能已被关闭/进程已被清理，退出路径不抛


def _curl_download(url, dest_path, total, on_progress, proxy="", registry=None):
    """跑一次 curl 下载（支持续传），每秒回报进度。返回 (ok, 大小, 说明)。"""
    # -sS：静默进度条，只保留错误。进度条默认写 stderr，而这里在进程结束前不读管道；
    # 长下载（如 ffmpeg 150 MB）会把 4 KB 管道写满，curl 阻塞后表现为“永久卡住”。
    cmd = _curl_cmd(url, dest_path, proxy)
    if registry is not None and registry.closed:
        return False, 0, "已取消：启动器正在退出"
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            creationflags=NO_WINDOW)
    if registry is not None and not registry.add(proc):
        _close_quiet(proc.stdout)
        return False, 0, "已取消：启动器正在退出"
    _wait_curl(proc, dest_path, total, on_progress, registry)
    if registry is not None and registry.closed:
        _close_quiet(proc.stdout)
        return False, _dest_size(dest_path), "已取消：启动器正在退出"
    try:
        tail = (proc.stdout.read() or b"").decode("utf-8", "replace").strip()
    except Exception:
        tail = ""
    finally:
        _close_quiet(proc.stdout)
    size = _dest_size(dest_path)
    if proc.returncode != 0:
        return False, size, "curl 退出码 %s：%s" % (proc.returncode, _curl_tail(tail))
    if total and size != total:
        return False, size, "大小不符：%s / %s（再点一次会断点续传）" % (
            human_size(size), human_size(total))
    return True, size, "完成 %s" % human_size(size)


def _curl_tail(tail):
    """curl 把进度条也写在 stderr：去掉 `100 500k ...` 这类行，只留真正的错误。"""
    keep = [ln.strip() for ln in tail.splitlines()
            if ln.strip() and "--:--" not in ln and "%" not in ln]
    return " | ".join(keep[-3:])[:200]


def _url_quote(s):
    from urllib.parse import quote
    return quote(s, safe="/")


# ================================================================ 磁盘空间预检（P2）
def disk_free(path):
    """目标路径所在盘的可用字节；路径还不存在时向上找最近存在的祖先。"""
    p = os.path.abspath(path or ".")
    while p and not os.path.exists(p):
        parent = os.path.dirname(p)
        if parent == p:
            break
        p = parent
    try:
        return shutil.disk_usage(p).free
    except OSError:
        return 0


def disk_check(cfg, item):
    """安装/下载前的空间预检，返回 (ok, 可用, 需要, 目标根)。

    need 取值优先级：expect 之和（权重类，字节数精确）→ install_bytes（脚本类估算）。
    两样都没有（底座/节点等体积未知）时 need=0，直接放行 —— 不假装知道体积。
    """
    root = resolve_deploy_root(cfg, item.get("root", "comfy_dir"))
    need = 0
    if item.get("expect"):
        need = sum(x for x in dl.expects_of(item) if x)
    elif item.get("install_bytes"):
        need = int(item["install_bytes"])
    free = disk_free(root)
    return ((free >= need) if need else True), free, need, root


# ================================================================ GitHub 资产下载（P1：镜像回退）
# 国内直连 GitHub releases 常被卡；ghproxy 系镜像对 release 资产有效（handoff §2.3）。
GH_MIRRORS = ("https://ghproxy.net/", "https://gh-proxy.com/")


def gh_mirrors(url):
    """候选下载地址：原始直连 + 两个镜像前缀。"""
    return [url] + [m + url for m in GH_MIRRORS]


def gh_download(url, dest_path, expect=None, on_progress=None, registry=None):
    """从 GitHub 资产地址下载（curl 续传 + 镜像回退），返回 (ok, 大小, 说明)。

    镜像与直连拿到的是同一份文件，所以某一路断在中途时，下一路能接着 `curl -C -` 续传。
    """
    proxy = effective_proxy()
    dest_dir = os.path.dirname(dest_path)
    if dest_dir:
        os.makedirs(dest_dir, exist_ok=True)
    last = "无可用下载地址"
    for cand in gh_mirrors(url):
        if registry is not None and registry.closed:
            return False, (os.path.getsize(dest_path) if os.path.exists(dest_path) else 0), \
                "已取消：启动器正在退出"
        host = cand.split("/")[2] if "//" in cand else cand
        total = (expect or 0) or _probe_total(cand, proxy=proxy)
        if registry is not None and registry.closed:
            return False, (os.path.getsize(dest_path) if os.path.exists(dest_path) else 0), \
                "已取消：启动器正在退出"
        ok, size, msg = _curl_download(cand, dest_path, total, on_progress, proxy,
                                       registry=registry)
        if registry is not None and registry.closed:
            return False, size, "已取消：启动器正在退出"
        if ok and (not expect or size == expect):
            return True, size, "%s · %s" % (host, msg)
        last = "%s：%s" % (host, msg)
    size = os.path.getsize(dest_path) if os.path.exists(dest_path) else 0
    return False, size, last


# ================================================================ ffmpeg 一键装（P2）
# BtbN 的 win64-gpl 构建含 rawvideo + libx264/libx265（SeedVR2 要求的就是能力，不是"有没有 ffmpeg"）。
FFMPEG_ASSET = ("https://github.com/BtbN/FFmpeg-Builds/releases/latest/download/"
                "ffmpeg-master-latest-win64-gpl.zip")


def ffmpeg_capable(exe):
    """能力探测：能读 rawvideo + 能编 libx265。AGENTS 明确不许只看文件是否存在。"""
    def _has(args, needle):
        try:
            r = subprocess.run([exe, "-hide_banner"] + args, capture_output=True, text=True,
                               errors="replace", creationflags=NO_WINDOW, timeout=20)
        except Exception:
            return False
        return needle in (r.stdout or "") + (r.stderr or "")
    return _has(["-demuxers"], "rawvideo") and _has(["-encoders"], "libx265")


def install_ffmpeg(cfg, on_progress=None, registry=None):
    """下载 BtbN 完整版 ffmpeg 并铺到 ffmpeg_dir，返回 (ok, 说明)。

    只把 exe 放进目标目录，**不改注册表级 PATH** —— PATH 由用户按手册常见问题第 8 条自行添加
    （程序擅自改系统环境变量属于越权，也难回滚）。
    """
    target = str(cfg.get("ffmpeg_dir") or "")
    if not target:
        return False, "ffmpeg 目录未配置"
    exe = os.path.join(target, "ffmpeg.exe")
    if os.path.isfile(exe) and ffmpeg_capable(exe):
        return True, "已存在完整版 ffmpeg，跳过"
    tmp_zip = os.path.join(tempfile.gettempdir(), os.path.basename(FFMPEG_ASSET))
    if os.path.exists(tmp_zip):
        try:
            os.remove(tmp_zip)          # 上次残件可能来自不同镜像，重下更稳
        except OSError:
            pass
    ok, size, msg = gh_download(FFMPEG_ASSET, tmp_zip, on_progress=on_progress,
                                registry=registry)
    if not ok:
        return False, "下载失败：%s" % msg
    if registry is not None and registry.closed:
        return False, "已取消：启动器正在退出"
    try:
        with zipfile.ZipFile(tmp_zip) as z:
            members = [n for n in z.namelist()
                       if n.endswith("/bin/ffmpeg.exe") or n.endswith("/bin/ffprobe.exe")]
            if len(members) < 2:
                return False, "压缩包里没有 bin/ffmpeg.exe + ffprobe.exe"
            os.makedirs(target, exist_ok=True)
            for m in members:
                with z.open(m) as src, open(os.path.join(target, os.path.basename(m)), "wb") as dst:
                    shutil.copyfileobj(src, dst, 1 << 20)
    except (zipfile.BadZipFile, OSError) as exc:
        return False, "解压失败：%s" % exc
    finally:
        try:
            os.remove(tmp_zip)
        except OSError:
            pass
    if not ffmpeg_capable(exe):
        return False, "已解压但能力探测不过（缺 rawvideo 或 libx265）"
    return True, "已安装到 %s（%s）" % (target, human_size(size))
