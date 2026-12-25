# -*- coding: utf-8 -*-
"""发版一条命令：打包 exe → 出整包 zip → 建 tag → 建 Release → 传资产。

为什么要有它（2026-10-30 手工发 v1.12.0 时的实录）：
    那一次是 6 步手工操作，踩了 3 个坑 ——
      ① `POST /releases` 带 `target_commitish=<短 SHA>` 报 422 `tag_name is not a valid tag`，
         必须先 `POST /git/refs` 把 tag 建出来（且要 40 位完整 SHA）；
      ② PyInstaller 单文件是「引导进程 + 子进程」两段，冒烟时按父 PID 找窗口永远找不到；
      ③ `TCL_LIBRARY` 必须在**当前环境**里显式覆盖（父进程若留着别的 PyInstaller 程序的
         同名变量，打出来的 exe 一启动就 `No module named 'tkinter'`，而构建照样 exit 0）。
    这三条现在都固化进本脚本，另加一道「体积 + TOC」断言防假发版。

用法：
    set GH_TOKEN=ghp_xxx
    python 发版.py --version v1.13.0 --launcher v1.6.0            # 真发
    python 发版.py --version v1.13.0 --launcher v1.6.0 --dry-run  # 只打包出 zip，不碰 GitHub
    python 发版.py ... --skip-build                               # 复用 dist 里已有的 exe
"""
import argparse
import base64
import hashlib
import io
import json
import os
import re
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile

import 在线更新 as up

HERE = os.path.dirname(os.path.abspath(__file__))
DEPLOY_ROOT = os.path.dirname(HERE)
SPEC = "VideoLauncher.spec"
EXE_NAME = "ComfyUI启动器.exe"
MIN_EXE_BYTES = 12 * 1024 * 1024        # 正常 ~13.3 MB；无 tkinter 的坏包约 10.19 MB
DIST = os.path.join(HERE, "dist")
BUILD_LOG = os.path.join(HERE, "build", "发版构建.log")
TCL_REL = os.path.join("tcl", "tcl8.6")
TK_REL = os.path.join("tcl", "tk8.6")
APP_RELEASES_REPO = "Simiely/app-releases"
UPDATE_MANIFEST_PATH = "video-launcher/latest.json"


# ---------------------------------------------------------------- 小工具
def run(cmd, cwd=None, env=None, timeout=900, check=True):
    print("  $ %s" % " ".join(cmd if isinstance(cmd, list) else [cmd]))
    r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout)
    if check and r.returncode != 0:
        tail = (r.stdout or "")[-800:] + (r.stderr or "")[-800:]
        raise SystemExit("命令失败（rc=%s）：\n%s" % (r.returncode, tail))
    return r


def git(*args, check=True):
    return run(["git"] + list(args), cwd=DEPLOY_ROOT, check=check)


def app_ver():
    with io.open(os.path.join(HERE, "视频方案启动器.py"), encoding="utf-8") as fh:
        m = re.search(r'^APP_VER = "(v[\d.]+)"', fh.read(), re.M)
    return m.group(1) if m else ""


def remote_repo():
    """从 origin URL 解出 owner/repo（SSH 与 HTTPS 两种写法都吃）。"""
    url = git("remote", "get-url", "origin").stdout.strip()
    m = re.search(r"[:/]([^/:]+/[^/]+?)(?:\.git)?$", url)
    if not m:
        raise SystemExit("无法从 remote 解析 owner/repo：%s" % url)
    return m.group(1)


def changelog_section(md_path, version):
    """取 CHANGELOG 里某个版本号到下一个版本号之间的正文（发版说明直接复用，不手抄）。"""
    with io.open(md_path, encoding="utf-8") as fh:
        text = fh.read()
    pat = re.compile(r"^## %s\b.*?$(.*?)(?=^## |\Z)" % re.escape(version), re.M | re.S)
    m = pat.search(text)
    return m.group(1).strip() if m else ""


def remote_head():
    """远端 main 的 sha，取不到返回 ""。

    优先走 API（有 GH_TOKEN 时）：这台机器 git 直连 GitHub 时通时断，走代理还会 502，
    `git ls-remote` 经常直接失败 —— 而"HEAD 是否已推送"恰恰是发版前最该拦的一项。
    API 在发布时本来就要用，顺带把这项检查做可靠。
    """
    try:
        repo = remote_repo()
    except SystemExit:
        return ""
    if os.environ.get("GH_TOKEN"):
        try:
            return api("GET", "/repos/%s/commits/main" % repo, tries=2).get("sha", "")
        except SystemExit as exc:                  # API 也不通：退回 git，再不行就放行
            msg = str(exc)
            if "HTTP 401" in msg:
                print("  [注意] GH_TOKEN 无效（401，多为环境里残留的过期变量）—— 跳过远端比对")
            else:
                print("  [注意] API 查远端失败：%s" % msg[:80])
    ls = run(["git", "-c", "credential.helper=", "-c", "http.proxy=", "-c", "https.proxy=",
              "ls-remote", "origin", "main"], cwd=DEPLOY_ROOT, check=False)
    return (ls.stdout or "").split("\t")[0].strip()


# ---------------------------------------------------------------- 1. 前置检查
def preflight(args):
    print("[1/6] 前置检查")
    status = git("status", "--porcelain").stdout.strip()
    if status:
        raise SystemExit("工作区不干净，先提交：\n%s" % status)
    head = git("rev-parse", "HEAD").stdout.strip()
    local = app_ver()
    print("  HEAD=%s  APP_VER=%s" % (head[:12], local))
    if local != args.launcher:
        raise SystemExit("APP_VER (%s) 与 --launcher (%s) 不一致：先改 视频方案启动器.py 再发版"
                         % (local, args.launcher))
    remote_sha = remote_head()
    if remote_sha and remote_sha != head:
        msg = "本地 HEAD 与远端不一致（远端 %s）：先 push 再发版" % remote_sha[:12]
        if args.dry_run:
            print("  [dry-run 放行] " + msg)
        else:
            raise SystemExit(msg)
    elif remote_sha:
        print("  远端 main 已同步")
    else:
        print("  [注意] 读不到远端（ls-remote 失败），继续")
    return head


# ---------------------------------------------------------------- 2. 用例（发版前必过）
# 为什么放在发版流程里而不是靠 CI：这个仓库没有 CI（GitHub 要求 workflow 文件的 PAT 带
# `workflow` scope，手上的 token 只有 `repo`），而"改完记得跑用例"是纯记忆。
# 两套用例都不依赖 tkinter，任何 python 3.12+ 都能跑，成本 0.6 秒。
SUITES = (
    ("启动器", HERE, "tests"),
    ("VEHelper", os.path.join(DEPLOY_ROOT, "04-VisualEnhancer"), "tests"),
)


def run_tests(args):
    if args.skip_tests:
        print("[2/6] 用例：跳过（--skip-tests）")
        return
    print("[2/6] 用例（发版前必过）")
    # 文字规范也当前置门禁：中文 .ps1 掉 BOM、index 混进 CRLF 这类问题，
    # 在发出去的包里才暴露就晚了。
    checker = os.path.join(DEPLOY_ROOT, "tools", "check_text.py")
    if os.path.exists(checker):
        r = subprocess.run([sys.executable, checker], cwd=DEPLOY_ROOT,
                           capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=120)
        tail = [ln for ln in (r.stdout or "").strip().splitlines() if ln.strip()][-2:]
        print("  %-8s %s" % ("文字规范", " / ".join(tail) or "(无输出)"))
        if r.returncode != 0:
            raise SystemExit("文字规范检查失败，中止发版：\n%s" % (r.stdout or r.stderr)[-800:])

    ps_checker = os.path.join(DEPLOY_ROOT, "tools", "check_ps.ps1")
    if os.path.exists(ps_checker):
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                                "-File", ps_checker], cwd=DEPLOY_ROOT,
                               capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=120)
        except FileNotFoundError:
            print("  %-8s 跳过（找不到 powershell）" % "PS 语法")
        else:
            tail = [ln for ln in (r.stdout or "").strip().splitlines() if ln.strip()][-1:]
            print("  %-8s %s" % ("PS 语法", " / ".join(tail) or "(无输出)"))
            if r.returncode != 0:
                raise SystemExit("PowerShell 语法检查失败，中止发版：\n%s" % (r.stdout or r.stderr)[-800:])
    for name, cwd, start in SUITES:
        r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", start],
                           cwd=cwd, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=600)
        tail = [ln for ln in (r.stderr or "").strip().splitlines() if ln.strip()][-2:]
        print("  %-8s %s" % (name, " / ".join(tail) or "(无输出)"))
        if r.returncode != 0:
            raise SystemExit("用例失败，中止发版：%s\n%s" % (name, (r.stderr or "")[-800:]))


# ---------------------------------------------------------------- 3. 打包
def build(args):
    exe = os.path.join(DIST, EXE_NAME)
    if args.skip_build:
        print("[3/6] 打包：跳过（--skip-build），复用 %s" % exe)
    else:
        print("[3/6] 打包 exe")
        run(["taskkill", "/F", "/IM", EXE_NAME], check=False)      # 运行中的 exe 会锁 dist
        env = dict(os.environ)
        # 必须**强制覆盖**：父进程可能是别的 PyInstaller 程序，留着它自己的 TCL_LIBRARY，
        # 打出来的 exe 会缺 tkinter（体积掉到 10.19 MB，构建却 exit 0）。
        env["TCL_LIBRARY"] = os.path.join(sys.base_prefix, TCL_REL)
        env["TK_LIBRARY"] = os.path.join(sys.base_prefix, TK_REL)
        os.makedirs(os.path.dirname(BUILD_LOG), exist_ok=True)
        r = subprocess.run([sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm", SPEC],
                           cwd=HERE, env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=1800)
        with io.open(BUILD_LOG, "w", encoding="utf-8") as fh:
            fh.write((r.stdout or "") + "\n" + (r.stderr or ""))
        if r.returncode != 0:
            raise SystemExit("打包失败，详见 %s" % BUILD_LOG)
    size = os.path.getsize(exe) if os.path.exists(exe) else 0
    print("  产物 %s  %.2f MB" % (EXE_NAME, size / 1e6))
    if size < MIN_EXE_BYTES:
        raise SystemExit("体积只有 %.2f MB（正常约 13.3 MB）—— 很可能打出了没有 tkinter 的坏包，"
                         "检查 TCL_LIBRARY / TK_LIBRARY" % (size / 1e6))
    if not args.skip_build:
        log = io.open(BUILD_LOG, encoding="utf-8").read()
        if "pyi_rth__tkinter" not in log:
            raise SystemExit("构建日志里没有 pyi_rth__tkinter —— tkinter 很可能被排除，别发这个包")
    print("  tkinter 检查通过（体积 + pyi_rth__tkinter 双判据）")
    return exe, size


# ---------------------------------------------------------------- 3. 整包 zip
def make_zip(args, exe):
    print("[4/6] 生成整包 zip")
    out = os.path.join(DIST, "video-upscale-deploy-%s.zip" % args.version)
    run(["git", "archive", "--format=zip", "-o", out, "HEAD"], cwd=DEPLOY_ROOT)
    with zipfile.ZipFile(out, "a", zipfile.ZIP_DEFLATED) as z:
        z.write(exe, "launcher/" + EXE_NAME)
    print("  %s  %.2f MB" % (os.path.basename(out), os.path.getsize(out) / 1e6))
    return out


# ---------------------------------------------------------------- 4/5. GitHub
def _opener():
    # 必须保留证书校验：这里带着 GH_TOKEN 走 GitHub API / 上传资产，
    # CERT_NONE 等于把 token 和产物暴露给任何中间人。代理软件要做 TLS 拦截，
    # 应该给系统装根证书，而不是在发版脚本里关校验。
    return urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                       urllib.request.HTTPSHandler(
                                           context=ssl.create_default_context()))


def sha256_file(path):
    """整文件 sha256（4 MB 分块，几十 MB 的 exe/zip 几秒内完成）。"""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(4 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_sha256sums(directory, paths):
    """写 GNU 风格 SHA256SUMS（`<hash>  <文件名>`），返回文件路径。"""
    out = os.path.join(directory, "SHA256SUMS")
    with io.open(out, "w", encoding="utf-8", newline="\n") as fh:
        for p in paths:
            fh.write("%s  %s\n" % (sha256_file(p), os.path.basename(p)))
    return out


def remote_sha256(url):
    """重新下载已上传的资产并算哈希，用于上传后回验。"""
    h = hashlib.sha256()
    with _opener().open(url, timeout=180) as r:
        for chunk in iter(lambda: r.read(4 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def api(method, path, body=None, raw=None, host="api.github.com", tries=4,
        allow_404=False):
    token = os.environ.get("GH_TOKEN")
    if not token:
        raise SystemExit("缺 GH_TOKEN 环境变量（需要 repo scope）")
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request("https://%s%s" % (host, path), data=data, method=method,
                                 headers={"Authorization": "Bearer " + token,
                                          "Accept": "application/vnd.github+json",
                                          "User-Agent": "wb-release",
                                          "Content-Type": "application/octet-stream" if raw is not None
                                          else "application/json"})
    last = None
    for i in range(tries):
        try:
            with _opener().open(req, timeout=180) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode()[:200]
            if exc.code == 404 and allow_404:
                return None
            last = "HTTP %s %s" % (exc.code, detail)
            if exc.code in (401, 403, 404, 422):     # 认证/参数问题，重试没意义
                break
        except Exception as exc:                     # 网络抖动：重试
            last = repr(exc)
        time.sleep(5)
    raise SystemExit("GitHub 调用失败：%s（%s %s）" % (last, method, path))


def _manifest_notes(args):
    if getattr(args, "notes", ""):
        return args.notes
    sec = changelog_section(os.path.join(HERE, "CHANGELOG.md"), args.launcher)
    text = re.sub(r"[#*`>]+", "", sec)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:500] + ("…" if len(text) > 500 else "")


def make_update_bundle(args, exe, repo):
    """生成启动器专用更新 zip（根目录只有 exe）和 schema 2 latest.json。"""
    print("[5/6] 生成启动器更新包与 latest.json")
    update_name = "ComfyUI-Launcher-%s.zip" % args.launcher
    update_zip = os.path.join(DIST, update_name)
    if os.path.exists(update_zip):
        os.remove(update_zip)
    with zipfile.ZipFile(update_zip, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(exe, EXE_NAME)
    url = "https://github.com/%s/releases/download/%s/%s" % (repo, args.version, update_name)
    data = up.make_manifest(
        args.launcher, update_zip, url,
        notes=_manifest_notes(args), min_version=args.min_version)
    manifest_path = os.path.join(DIST, "latest.json")
    with io.open(manifest_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(up.manifest_text(data))
    print("  %s  %.2f MB" % (update_name, os.path.getsize(update_zip) / 1e6))
    print("  latest.json → app=%s v%s（min %s）"
          % (data["app"], data["version"], data["min_version"]))
    return update_zip, manifest_path, data


def publish_manifest(args, manifest_path, repo):
    """把 latest.json 写进 Simiely/app-releases 的 video-launcher/latest.json。"""
    if args.dry_run:
        print("  [dry-run] 将写 %s:%s" % (APP_RELEASES_REPO, UPDATE_MANIFEST_PATH))
        return
    with io.open(manifest_path, encoding="utf-8") as fh:
        text = fh.read()
    path = "/repos/%s/contents/%s" % (APP_RELEASES_REPO, UPDATE_MANIFEST_PATH)
    existing = api("GET", path, allow_404=True, tries=2)
    body = {
        "message": "feat(video-launcher): 发布 v%s 在线更新清单"
                   % up.normalize_version(args.launcher),
        "content": base64.b64encode(text.encode("utf-8")).decode("ascii"),
        "branch": "main",
    }
    if existing and existing.get("sha"):
        body["sha"] = existing["sha"]
    try:
        res = api("PUT", path, body)
    except SystemExit as exc:
        raise SystemExit(
            "Release 资产已上传，但 app-releases 清单写入失败"
            "（检查 token 对 %s 的写权限后执行 --manifest-only 重试）：%s"
            % (APP_RELEASES_REPO, exc))
    sha = ((res or {}).get("commit") or {}).get("sha") or ""
    print("  更新清单已发布：%s@main（%s）" % (UPDATE_MANIFEST_PATH, sha[:12] or "ok"))


def publish(args, exe, exe_size, zip_path, head, update_zip, manifest_path, manifest):
    repo = remote_repo()
    exe_asset = "ComfyUI-Launcher-%s.exe" % args.launcher
    update_asset = os.path.basename(update_zip)
    zip_asset = os.path.basename(zip_path)

    print("[6/6] 建 tag、Release 与上传资产（%s）" % repo)
    if args.dry_run:
        print("  [dry-run] 将建 tag %s @ %s，资产：%s / %s / %s / latest.json / SHA256SUMS"
              % (args.version, head[:12], exe_asset, update_asset, zip_asset))
        publish_manifest(args, manifest_path, repo)
        print("  [dry-run] latest.json 摘要：v%s，%d 字节，sha256 %s…"
              % (manifest["version"], manifest["platforms"][up.PLATFORM]["size"],
                 manifest["platforms"][up.PLATFORM]["sha256"][:12]))
        return
    # ① 先建 tag ref：直接给 /releases 传 target_commitish 短 SHA 会 422，且 tag 必须 40 位
    ref = "refs/tags/%s" % args.version
    got = api("GET", "/repos/%s/git/matching-refs/tags/%s" % (repo, args.version), tries=2)
    if not got:
        api("POST", "/repos/%s/git/refs" % repo, {"ref": ref, "sha": head})
        print("  tag 已建：%s" % args.version)
    else:
        print("  tag 已存在，复用：%s" % args.version)

    # ② Release（不再传 target_commitish）
    body = "## 启动器 %s\n\n%s\n" % (args.launcher, changelog_section(
        os.path.join(HERE, "CHANGELOG.md"), args.launcher) or "（见 CHANGELOG）")
    rel = api("POST", "/repos/%s/releases" % repo, {
        "tag_name": args.version,
        "name": "%s · 启动器 %s" % (args.version, args.launcher),
        "body": body,
    })
    print("  Release: %s" % rel["html_url"])

    print("  上传资产")
    # 附一份 SHA256SUMS：下载端（以及用户手工核对）不必再信任"大小一样"。
    sums_path = write_sha256sums(DIST, (exe, zip_path, update_zip, manifest_path))
    uploads = (
        (exe, exe_asset), (update_zip, update_asset), (zip_path, zip_asset),
        (manifest_path, "latest.json"), (sums_path, "SHA256SUMS"),
    )
    for path, name in uploads:
        size = os.path.getsize(path)
        local_hash = sha256_file(path)
        print("  %s（%.2f MB，sha256 %s…）…" % (name, size / 1e6, local_hash[:12]))
        with open(path, "rb") as f:
            payload = f.read()
        asset = api("POST", "/repos/%s/releases/%s/assets?name=%s" % (repo, rel["id"], name),
                    raw=payload, host="uploads.github.com")
        if asset.get("size") != size:
            raise SystemExit("上传大小不符：%s vs %s" % (asset.get("size"), size))
        # 上传后必须回验内容，不能只看大小：大小对、内容坏的包一样会发生。
        # GitHub 新版 API 会回 digest，直接比对；没有就重新下载资产算一遍。
        digest = str(asset.get("digest") or "")
        if digest.startswith("sha256:"):
            got = digest.split(":", 1)[1].lower()
            how = "digest"
        else:
            got, how = remote_sha256(asset["browser_download_url"]), "回下载"
        if got != local_hash:
            raise SystemExit("上传后校验失败（%s）：%s ≠ %s" % (how, got, local_hash))
        print("    → %s（%s 校验通过）" % (asset["browser_download_url"], how))
    publish_manifest(args, manifest_path, repo)
    print("\n完成：%s" % rel["html_url"])


def manifest_only(args):
    """Release 已成功但清单写入失败时的补救入口：复用 dist 压缩包只重发清单。"""
    repo = remote_repo()
    update_name = "ComfyUI-Launcher-%s.zip" % args.launcher
    update_zip = os.path.join(DIST, update_name)
    if not os.path.isfile(update_zip):
        raise SystemExit("找不到更新包 %s，先完成一次发版构建" % update_zip)
    url = "https://github.com/%s/releases/download/%s/%s" % (repo, args.version, update_name)
    data = up.make_manifest(
        args.launcher, update_zip, url,
        notes=_manifest_notes(args), min_version=args.min_version)
    manifest_path = os.path.join(DIST, "latest.json")
    with io.open(manifest_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(up.manifest_text(data))
    publish_manifest(args, manifest_path, repo)


def main():
    ap = argparse.ArgumentParser(description="一条命令发版（打包 + zip + tag + Release + 资产）")
    ap.add_argument("--version", required=True, help="仓库版本，如 v1.13.0")
    ap.add_argument("--launcher", required=True, help="启动器版本（须等于 APP_VER），如 v1.6.0")
    ap.add_argument("--min-version", default=up.MIN_AUTO_UPDATE_VERSION,
                    help="允许自动更新的最低启动器版本（默认 %s）" % up.MIN_AUTO_UPDATE_VERSION)
    ap.add_argument("--notes", default="", help="在线更新说明（默认取启动器 CHANGELOG 摘要）")
    ap.add_argument("--dry-run", action="store_true", help="只打包与出 zip，不碰 GitHub")
    ap.add_argument("--skip-build", action="store_true", help="复用 dist 里已有 exe")
    ap.add_argument("--skip-tests", action="store_true", help="跳过发版前的用例（不建议）")
    ap.add_argument("--manifest-only", action="store_true",
                    help="复用 dist 里的更新包，只重发 app-releases 清单")
    args = ap.parse_args()

    if args.manifest_only:
        manifest_only(args)
        return 0
    head = preflight(args)
    run_tests(args)
    exe, exe_size = build(args)
    zip_path = make_zip(args, exe)
    repo = remote_repo()
    update_zip, manifest_path, manifest = make_update_bundle(args, exe, repo)
    publish(args, exe, exe_size, zip_path, head, update_zip, manifest_path, manifest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
