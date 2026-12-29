# -*- coding: utf-8 -*-
"""云端预设同步 —— 从 GitHub main 拉取 workflows 清单与变更的 UI 预设。

流程：先取小型 `workflows/preset-index.json` 清单（含每份 UI 预设的 sha256），
再按需下载新增/变更的 JSON，校验哈希与 UI 格式后原子写入 workflow-library。
用户改过的文件永不覆盖，用户删掉的内置件不会复活；网络失败由控制器回退本地内置。
"""
import hashlib
import json
import os
import re
import ssl
import time
import urllib.parse
import urllib.request

import 部署资源 as dr
from 运行时 import profile_of_cfg, workflow_profile_dest, workflows_dir

REMOTE_REPO = "Simiely/video-upscale-deploy"
REMOTE_BRANCH = "main"
INDEX_REL = "workflows/preset-index.json"
INDEX_ENV = "LAUNCHER_PRESET_INDEX"
INDEX_MIRRORS = ("https://ghproxy.net/", "https://gh-proxy.com/")
TIMEOUT = 15
MAX_INDEX_BYTES = 512 * 1024
MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_FILES = 200

_SHA_RE = re.compile(r"^[0-9a-f]{64}$")


class PresetSyncError(Exception):
    """云端预设同步中可向用户解释的错误。"""


def _https_url(value, field):
    text = str(value or "").strip()
    parts = urllib.parse.urlparse(text)
    if parts.scheme != "https" or not parts.netloc:
        raise PresetSyncError("%s 必须是 https 地址" % field)
    return text


def index_urls(repo=REMOTE_REPO, branch=REMOTE_BRANCH):
    override = (os.environ.get(INDEX_ENV) or "").strip()
    if override:
        return [_https_url(override, "预设清单地址")]
    raw = "https://raw.githubusercontent.com/%s/%s/%s" % (repo, branch, INDEX_REL)
    gh = "https://github.com/%s/raw/%s/%s" % (repo, branch, INDEX_REL)
    urls = [raw, gh]
    for mirror in INDEX_MIRRORS:
        urls.append(mirror + raw)
        urls.append(mirror + gh)
    urls.append("https://cdn.jsdelivr.net/gh/%s@%s/%s" % (repo, branch, INDEX_REL))
    return list(dict.fromkeys(urls))


def file_urls(path, repo=REMOTE_REPO, branch=REMOTE_BRANCH):
    qpath = urllib.parse.quote(path, safe="/")
    raw = "https://raw.githubusercontent.com/%s/%s/%s" % (repo, branch, qpath)
    gh = "https://github.com/%s/raw/%s/%s" % (repo, branch, qpath)
    urls = [raw, gh]
    for mirror in INDEX_MIRRORS:
        urls.append(mirror + raw)
        urls.append(mirror + gh)
    urls.append("https://cdn.jsdelivr.net/gh/%s@%s/%s" % (repo, branch, qpath))
    return list(dict.fromkeys(urls))


def _opener(proxy=""):
    handlers = []
    if proxy:
        handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    else:
        handlers.append(urllib.request.ProxyHandler({}))
    handlers.append(urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    return urllib.request.build_opener(*handlers)


def _cache_bust(url):
    parts = urllib.parse.urlsplit(url)
    query = urllib.parse.parse_qsl(parts.query)
    query.append(("t", str(int(time.time() * 1000))))
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path,
                                    urllib.parse.urlencode(query), parts.fragment))


def _read_url(url, max_bytes, timeout, proxy):
    """打开 URL 并限制读取大小；测试可替换本函数。"""
    req = urllib.request.Request(_cache_bust(url), headers={
        "User-Agent": "ComfyUILauncher/1.0",
        "Accept": "application/json, application/octet-stream;q=0.9, */*;q=0.8",
        "Cache-Control": "no-cache",
    })
    with _opener(proxy).open(req, timeout=timeout) as resp:
        length = resp.headers.get("Content-Length") if resp.headers else None
        if length:
            try:
                if int(length) > max_bytes:
                    raise PresetSyncError("响应过大")
            except ValueError:
                pass
        data = resp.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise PresetSyncError("响应过大")
    return data


def parse_index(raw):
    """解析并校验 preset-index.json，返回 [{'path','sha256','size'}, ...]。"""
    if isinstance(raw, dict):
        data = raw
    else:
        if isinstance(raw, (bytes, bytearray)):
            try:
                raw = raw.decode("utf-8-sig")
            except UnicodeDecodeError as exc:
                raise PresetSyncError("预设清单不是 UTF-8：%s" % exc) from exc
        try:
            data = json.loads(raw)
        except (TypeError, ValueError) as exc:
            raise PresetSyncError("预设清单 JSON 解析失败：%s" % exc) from exc
    if not isinstance(data, dict):
        raise PresetSyncError("预设清单格式非法")
    if data.get("version") != 1:
        raise PresetSyncError("不支持的预设清单版本：%r" % data.get("version"))
    files = data.get("files")
    if not isinstance(files, list) or not files:
        raise PresetSyncError("预设清单没有文件")
    if len(files) > MAX_FILES:
        raise PresetSyncError("预设清单文件数过多")
    out, seen = [], set()
    for item in files:
        if not isinstance(item, dict):
            raise PresetSyncError("预设清单条目格式非法")
        path = str(item.get("path") or "").strip()
        if (not path.startswith("workflows/") or "\\" in path
                or ":" in path or path.startswith("/")):
            raise PresetSyncError("预设路径非法：%s" % path)
        parts = path.split("/")
        if any(p in ("", ".", "..") for p in parts):
            raise PresetSyncError("预设路径非法：%s" % path)
        if any(p in dr.SKIP_WORKFLOW_DIRS for p in parts[:-1]):
            raise PresetSyncError("预设路径位于跳过目录：%s" % path)
        if not path.lower().endswith(".json"):
            raise PresetSyncError("预设路径不是 JSON：%s" % path)
        if path in seen:
            raise PresetSyncError("预设路径重复：%s" % path)
        sha = str(item.get("sha256") or "").strip().lower()
        if not _SHA_RE.match(sha):
            raise PresetSyncError("预设文件 sha256 非法：%s" % path)
        size = item.get("size")
        if size is not None:
            if (isinstance(size, bool) or not isinstance(size, int)
                    or size <= 0 or size > MAX_FILE_BYTES):
                raise PresetSyncError("预设文件大小非法：%s" % path)
        seen.add(path)
        out.append({"path": path, "sha256": sha, "size": size})
    return out


def fetch_index(urls=None, timeout=TIMEOUT, proxy=""):
    """按候选地址拉取并解析云端预设清单。"""
    candidates = list(urls) if urls is not None else index_urls()
    last = "无可用预设清单地址"
    for url in candidates:
        _https_url(url, "预设清单地址")
        try:
            raw = _read_url(url, MAX_INDEX_BYTES, timeout, proxy)
            return parse_index(raw)
        except Exception as exc:
            last = "%s：%s" % (urllib.parse.urlparse(url).netloc, exc)
    raise PresetSyncError("拉取云端预设清单失败：%s" % last)


def _validate_ui_bytes(data, path):
    try:
        text = data.decode("utf-8-sig")
        obj = json.loads(text)
    except (UnicodeDecodeError, ValueError) as exc:
        raise PresetSyncError("预设 JSON 解析失败：%s（%s）" % (path, exc)) from exc
    if not isinstance(obj, dict) or not isinstance(obj.get("nodes"), list):
        raise PresetSyncError("不是可打开的 UI 工作流：%s" % path)


def download_file(path, sha256, timeout=TIMEOUT, proxy=""):
    """按候选地址下载单个预设：校验 sha256 与 UI 格式后才返回字节。"""
    last = "无可用下载地址"
    for url in file_urls(path):
        _https_url(url, "预设下载地址")
        try:
            data = _read_url(url, MAX_FILE_BYTES, timeout, proxy)
            got = hashlib.sha256(data).hexdigest()
            if got != sha256.lower():
                raise PresetSyncError("sha256 校验失败")
            _validate_ui_bytes(data, path)
            return data
        except Exception as exc:
            last = "%s：%s" % (urllib.parse.urlparse(url).netloc, exc)
    raise PresetSyncError("下载预设失败：%s（%s）" % (path, last))


def _atomic_write(target, data):
    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        tmp = target + ".tmp"
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.replace(tmp, target)
    except OSError as exc:
        raise PresetSyncError("写入预设失败：%s（%s）" % (target, exc)) from exc


def apply_remote_entries(cfg, entries, download_fn):
    """把已校验的远端清单应用到 workflow-library，返回 (新增, 更新, 跳过, 下载, 说明)。

    规则与本地同步一致，但云端来源额外保护：
      · 用户自己的同名文件 / 用户改过的文件 → 跳过，不下载不覆盖
      · 用户删掉过的 manifest 文件（目标不存在）→ 跳过，不复活
      · 目标存在、manifest 未改过且 hash 已等于远端 → 跳过，不重复下载
      · 其余新增/变更才调用 download_fn 并原子替换
    """
    if not workflows_dir(cfg):
        raise PresetSyncError("comfy_dir 没配置，无法定位工作流目录")
    dst = dr.ensure_workflow_dir(cfg)
    if not dst:
        raise PresetSyncError("无法创建工作流目录")
    mpath = dr._manifest_path(cfg)
    manifest, sources = dr._load_manifest_state(mpath)
    profile = profile_of_cfg(cfg)

    # 与本地扫描同口径去重：根目录文件优先（优先级排序后 setdefault）。
    chosen = {}
    ordered = sorted(entries, key=lambda e: (str(e.get("path", "")).count("/"),
                                             str(e.get("path", ""))))
    for entry in ordered:
        path = entry["path"]
        sub = path[len("workflows/"):]
        dest = dr._dest_rel_from_workflow_rel(sub)
        allowed, dest = workflow_profile_dest(dest, profile)
        if not allowed:
            continue
        chosen.setdefault(dest, entry)

    added = updated = skipped = downloaded = 0
    for dest, entry in sorted(chosen.items()):
        target = os.path.join(dst, *dest.split("/"))
        old_hash = manifest.get(dest)
        remote_hash = entry["sha256"]
        if not os.path.isfile(target):
            if os.path.exists(target) or old_hash:
                skipped += 1          # 异常路径或用户删掉的模板：尊重，不复活
                continue
            existed = False
        else:
            if not old_hash:
                skipped += 1          # 用户自己的同名文件：永不碰
                continue
            try:
                cur_hash = dr._file_sha256(target)
            except OSError:
                cur_hash = ""
            if cur_hash != old_hash:
                skipped += 1          # 用户改过的版本：永不覆盖
                continue
            if cur_hash == remote_hash:
                skipped += 1          # 已是最新，无需下载
                continue
            existed = True

        data = download_fn(entry["path"], remote_hash)
        if not isinstance(data, (bytes, bytearray)):
            raise PresetSyncError("下载器返回内容非法：%s" % entry["path"])
        got = hashlib.sha256(data).hexdigest()
        if got != remote_hash:
            raise PresetSyncError("预设 sha256 校验失败：%s" % entry["path"])
        _validate_ui_bytes(bytes(data), entry["path"])
        _atomic_write(target, bytes(data))
        if existed:
            updated += 1
        else:
            added += 1
        downloaded += 1
        manifest[dest] = remote_hash
        sources[dest] = "remote"
        dr._save_manifest_state(mpath, manifest, sources)

    dr._save_manifest_state(mpath, manifest, sources)
    return added, updated, skipped, downloaded, "云端预设目录：%s" % dst


def sync_remote(cfg, *, proxy="", timeout=TIMEOUT, urls=None, download_fn=None):
    """拉取云端清单并应用到 workflow-library；失败抛 PresetSyncError。"""
    entries = fetch_index(urls=urls, timeout=timeout, proxy=proxy)
    fn = download_fn or (lambda path, sha: download_file(
        path, sha, timeout=timeout, proxy=proxy))
    return apply_remote_entries(cfg, entries, fn)
