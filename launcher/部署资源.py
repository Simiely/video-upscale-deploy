# -*- coding: utf-8 -*-
"""部署资源管理 —— 清单探测、工作流库与同步、部署根解析。

从原 部署下载.py 拆出（v1.12.0）：本模块只关心“本机已有什么”，
不发起任何联网下载；联网与安装留在 部署下载.py。
依赖单向：部署下载.py → 部署资源.py → 部署清单 / 运行时。
"""
import hashlib
import json
import os
import re
import shutil
import subprocess

import 部署清单 as dl
from 运行时 import (NO_WINDOW, profile_of_cfg, workflow_library_dir,
                  workflow_profile_dest, workflows_dir)


# ================================================================ 缺失部署清单
def deploy_inventory(cfg):
    """探测 部署清单.DEPLOY_ITEMS 的每一项，返回探测结果。

    返回：list of (key, 名称, 状态, 说明, 期望大小, 实际大小, 脚本)
      状态 ∈ {"就绪", "缺失", "不完整", "待升级"}
        · 就绪       ：root 下 check 文件全部存在，且（若有期望大小）大小达标
        · 不完整     ：某文件/目录实测大小 < 期望（"下了一半"），或 check 不全但有残件
        · 缺失       ：根未配置/不存在，或 check 文件/目录全不存在
        · 待升级     ：check 文件齐全，但条目 `version` 指定的版本与期望不一致
                       （v1.10.0：ComfyUI 底座 0.47.3 → 0.50.0 时给出「升级」按钮）

    v1.2.27：多返回一个「实际大小」（`path_size`）。
    以前只有权重文件写了 expect，于是目录型条目（custom_nodes/*、models/FlashVSR-v1.1…）
    在界面上全是「-」—— 用户看到的是一列半空的大小列。现在无论文件还是目录，
    都按磁盘真实占用显示（目录递归合计）。
    """
    return [_inventory_row(cfg, it) for it in dl.DEPLOY_ITEMS]


def _workflow_inventory_row(cfg, it):
    """「工作流目录」条目只看目录是否存在/可读；内置模板由 auto_sync 补齐。"""
    dst = workflows_dir(cfg)
    if not dst or not os.path.isdir(dst):
        return (it["key"], it["name"], "缺失",
                "工作流目录不存在：" + str(dst or "未配置"),
                None, 0, it["script"])
    have = _ui_workflow_names(dst)
    bundled = workflow_files(cfg)
    pending = [fn for fn in bundled if fn not in have]
    folders = sorted({fn.split("/", 1)[0] for fn in have if "/" in fn})
    note = "目录正常 · %d 份 UI 图" % len(have)
    if folders:
        note += "（%d 个模型文件夹）" % len(folders)
    if pending:
        note += "；%d 份内置模板待同步，启动时自动补齐" % len(pending)
    return (it["key"], it["name"], "就绪", note, None, path_size(dst), it["script"])


def _scan_checks(root, checks, expect_list):
    """按 check 列表扫描磁盘，返回 (缺失列表, 是否有大小不足, 实际占用)。"""
    missing = []
    partial = False
    actual = 0
    for rel, exp in zip(checks, expect_list):
        p = os.path.join(root, rel)
        if not os.path.exists(p):
            missing.append(rel)
            continue
        sz = path_size(p)
        actual += sz
        if exp and sz < exp:
            partial = True
    return missing, partial, actual


def _scan_status(missing, partial):
    """把扫描结果归成 (状态, 说明)。"""
    if missing:
        note = "缺：" + "、".join(missing)
        if partial:
            note += "；且部分文件大小不足（可能下了一半）"
        return ("不完整" if partial else "缺失"), note
    if partial:
        return "不完整", "文件存在但大小不足（可能下了一半）"
    return "就绪", ""


def _inventory_row(cfg, it):
    """探测单个部署条目；拆出后主函数只负责拼装，降低分支复杂度。"""
    key, name, script = it["key"], it["name"], it["script"]
    checks = list(it["check"])
    if not checks:
        if it.get("restore") == "workflows":
            return _workflow_inventory_row(cfg, it)
        return (key, name, "缺失",
                "部署仓库里没找到 workflows 目录，无法判定", None, 0, script)

    # expect 支持三种写法：None / 整数 / 与 check 等长的元组（H3 双 VAE 两文件大小不同）
    expect_list = dl.expects_of(it) if it["check"] else [None] * len(checks)
    total_expect = sum(x for x in expect_list if x) or None
    root = resolve_deploy_root(cfg, it.get("root", "comfy_dir"))
    if not root or not os.path.isdir(root):
        return (key, name, "缺失",
                "根目录未配置/不存在：" + str(root or it.get("root", "")),
                total_expect, 0, script)

    missing, partial, actual = _scan_checks(root, checks, expect_list)
    status, note = _scan_status(missing, partial)
    if status == "就绪" and it.get("version"):
        cur, want = _read_version(root, it["version"])
        if cur != want:
            return (key, name, "待升级",
                    "当前 %s → 锁 %s" % (("v" + cur) if cur else "版本未知",
                                        ("v" + want) if want else "未锁定"),
                    total_expect, actual, script)
    return (key, name, status, note, total_expect, actual, script)


def _read_version(root, spec):
    """按条目 `version=(相对 root 的文件, 正则, 期望版本)` 读出当前版本。

    读不到文件 / 匹配不到版本都返回 None（仍会判「待升级」，让升级脚本去修），
    不让损坏的版本文件把整份清单探测打崩。
    """
    rel, pattern, want = spec
    try:
        with open(os.path.join(root, rel), encoding="utf-8-sig") as fh:
            m = re.search(pattern, fh.read())
    except (OSError, re.error):
        return None, want
    return (m.group(1).strip() if m else None), want


def path_size(p):
    """文件 → 自身字节数；目录 → 递归合计；不存在 → 0。

    走 os.scandir 而不是 os.walk + getsize：实测 ComfyUI-Manager（14.8 MB / 上千文件）
    只要 36 ms，30 项全量探测不到 100 ms，主线程直接算不会卡。
    """
    try:
        if os.path.isfile(p):
            return os.path.getsize(p)
        if not os.path.isdir(p):
            return 0
    except OSError:
        return 0
    total = 0
    stack = [p]
    while stack:
        cur = stack.pop()
        try:
            with os.scandir(cur) as entries:
                for e in entries:
                    try:
                        if e.is_dir(follow_symlinks=False):
                            stack.append(e.path)
                        else:
                            total += e.stat(follow_symlinks=False).st_size
                    except OSError:
                        pass
        except OSError:
            pass
    return total


# 这些子目录里的 json 不铺进 ComfyUI：
# · _弃用-工作流   —— 残次品/重叠档（见根 .gitignore）
# · SeedVR2-画布原件 —— UI 格式原件，只给「加载到画布」参照
SKIP_WORKFLOW_DIRS = ("_弃用-工作流", "SeedVR2-画布原件")

# 模型文件夹（v1.10.3）：实体放 <deploy_root>/workflow-library/<模型>/，
# ComfyUI 的 user/default/workflows 通过 Windows 目录联接指过去。
MODEL_FOLDERS = ("FlashVSR", "SeedVR2", "MiniMax-H3", "Wan2.2", "LTX-2.5",
                 "Kandinsky", "Z-Image")
# 仓库 workflows/ 子目录名 → 库里模型文件夹名（其余同名沿用）
MODEL_FOLDER_ALIASES = {"MiniMax": "MiniMax-H3", "ZImage": "Z-Image"}


def _model_folder_for_name(fn):
    """按文件名前缀判断模型文件夹（兼容仓库根目录散放的测试/旧文件）。"""
    low = fn.lower()
    if low.startswith("flashvsr"):
        return "FlashVSR"
    if low.startswith("seedvr2"):
        return "SeedVR2"
    if low.startswith("minimax"):
        return "MiniMax-H3"
    if low.startswith("wan2.2") or low.startswith("wan22"):
        return "Wan2.2"
    if low.startswith("ltx"):
        return "LTX-2.5"
    if low.startswith("kandinsky"):
        return "Kandinsky"
    if low.startswith("z-image") or low.startswith("zimage"):
        return "Z-Image"
    return "未分类"


def _dest_rel_from_workflow_rel(rel):
    """workflows/ 内相对路径 → 目标库内相对路径（POSIX 斜杠）。"""
    parts = rel.replace("\\", "/").strip("/").split("/")
    if len(parts) > 1:
        folder = MODEL_FOLDER_ALIASES.get(parts[0], parts[0])
        return "/".join([folder] + parts[1:])
    return "%s/%s" % (_model_folder_for_name(parts[0]), parts[0])


def _dest_rel_for_source(src_root, path):
    """仓库里的工作流文件 → 目标库内的相对路径（POSIX 斜杠）。"""
    rel = os.path.relpath(path, src_root).replace(os.sep, "/")
    return _dest_rel_from_workflow_rel(rel)


def _is_link(path):
    try:
        return os.path.isjunction(path)
    except AttributeError:
        return os.path.islink(path)


def ensure_workflow_dir(cfg):
    """确保 ComfyUI 工作流目录存在（v1.10.3）。

    不存在时：在部署包建 ``workflow-library/``（含标准模型文件夹），并创建
    Windows 目录联接 ``<comfy_dir>/user/default/workflows → workflow-library``。
    mklink /J 失败则退回普通目录，不让启动失败。已存在（含联接）则原样返回。
    """
    dst = workflows_dir(cfg)
    if not dst:
        return ""
    if os.path.isdir(dst):
        return dst
    lib = workflow_library_dir(cfg)
    if lib:
        try:
            for folder in MODEL_FOLDERS:
                os.makedirs(os.path.join(lib, folder), exist_ok=True)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            res = subprocess.run(
                ["cmd", "/c", "mklink", "/J", dst, lib],
                capture_output=True, creationflags=NO_WINDOW)
            if res.returncode == 0 and os.path.isdir(dst):
                return dst
        except OSError:
            pass          # 建库/联接失败不阻塞：下面退回普通目录，由后续同步继续
    try:
        os.makedirs(dst, exist_ok=True)
    except OSError:
        pass              # 目录建不出来时让调用方按空目录/清单缺失处理，不在这里抛
    return dst


def _is_ui_workflow(path):
    """画布能直接打开的工作流 = UI 格式（带 nodes 数组）；API 图不铺。"""
    try:
        with open(path, encoding="utf-8-sig") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return False
    return isinstance(data, dict) and isinstance(data.get("nodes"), list)


def _bundled_workflow_items(cfg):
    """仓库 `workflows/` 下所有 UI 格式 json：{库内相对路径: 源路径}。

    v1.10.3：保留模型文件夹（仓库子目录映射到 MODEL_FOLDERS，根目录散文件按前缀归属）。
    v1.20.0：带 `12G/` / `16G/` 档位目录的内置工作流只同步当前档位，并在目标路径剥掉
    档位目录（同一份模板按档位切换，不在 ComfyUI 里并排出现两套）。
    """
    src = os.path.join(str((cfg or {}).get("deploy_root", "") or ""), "workflows")
    active = profile_of_cfg(cfg)
    out = {}
    if not os.path.isdir(src):
        return out
    for dirpath, dirnames, files in os.walk(src):
        dirnames[:] = [d for d in dirnames if d not in SKIP_WORKFLOW_DIRS]
        for fn in sorted(files):
            if fn.lower().endswith(".json"):
                path = os.path.join(dirpath, fn)
                if not _is_ui_workflow(path):
                    continue
                dest = _dest_rel_for_source(src, path)
                allowed, dest = workflow_profile_dest(dest, active)
                if allowed:
                    out.setdefault(dest, path)
    return out


def workflow_files(cfg):
    """部署仓库 `workflows/` 下所有 **UI 格式** json 在库内的相对路径（按模型分文件夹）。

    API 图（[API] 前缀或纯 class_type 结构）画布打不开，v1.8.0 起不再铺。
    """
    return sorted(_bundled_workflow_items(cfg))


def _ui_workflow_names(d):
    """递归列目录下 UI 格式 json（相对路径，POSIX 斜杠），跳过备份/隐藏目录。"""
    out = []
    try:
        for root, dirs, files in os.walk(d):
            dirs[:] = sorted(x for x in dirs if not x.startswith(("_", ".")))
            for fn in files:
                if not fn.lower().endswith(".json") or fn.startswith("."):
                    continue
                p = os.path.join(root, fn)
                if _is_ui_workflow(p):
                    out.append(os.path.relpath(p, d).replace(os.sep, "/"))
    except OSError:
        return []
    return sorted(out)


def _file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _manifest_path(cfg):
    """记录「哪些文件是启动器铺的、当时内容是什么」，放在用户目录下、工作流目录之外。

    不放进 workflows/：ComfyUI 会把那里的 .json 当工作流列出来。
    """
    comfy = str((cfg or {}).get("comfy_dir", "") or "")
    if not comfy:
        return ""
    return os.path.join(comfy, "user", "default", ".launcher-workflows.json")


def _load_manifest_state(path):
    """返回 (files, sources)：files=相对路径→已铺模板 sha256，sources=来源 local/remote。"""
    if not path:
        return {}, {}
    files, sources = {}, {}
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        raw_files = data.get("files") if isinstance(data, dict) else None
        if isinstance(raw_files, dict):
            files = {str(k): str(v) for k, v in raw_files.items()}
        raw_sources = data.get("sources") if isinstance(data, dict) else None
        if isinstance(raw_sources, dict):
            sources = {str(k): str(v) for k, v in raw_sources.items()
                       if str(v) in ("local", "remote")}
    except (OSError, ValueError):
        pass              # 文件缺失或 JSON 损坏：按空 manifest 处理，下次同步重新记录
    return files, sources


def _load_manifest(path):
    return _load_manifest_state(path)[0]


def _save_manifest_state(path, files, sources):
    if not path:
        return
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"version": 2, "files": files, "sources": sources}, fh,
                      ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except OSError:
        pass              # manifest 写失败不影响已铺出的文件，下次按未记录重新判断


def _save_manifest(path, files):
    """兼容旧调用：没有来源信息时整体按本地模板记录。"""
    _save_manifest_state(path, files, {k: "local" for k in files})


def _sync_workflows(cfg, respect_deletions):
    """内置 UI 工作流同步核心。返回 (copied, updated, skipped, msg)。

    规则（manifest 记录上次铺入时源文件 sha256）：
      · 目标不存在 + 从未铺过 → 新增（新内置模板）
      · 目标不存在 + 之前铺过   → 用户删的；respect_deletions=False（显式恢复）才补回
      · 目标存在 + 未在 manifest → 用户自己的文件，永远不碰
      · 目标存在 + 用户改过     → 保留用户版本，不覆盖
      · 目标存在 + 未改过 + 内置更新 → 更新到新模板
    """
    dep_root = str((cfg or {}).get("deploy_root", "") or "")
    src = os.path.join(dep_root, "workflows")
    if not os.path.isdir(src):
        return 0, 0, 0, "部署仓库里没有 workflows 目录：%s" % src
    dst = workflows_dir(cfg)
    if not dst:
        return 0, 0, 0, "comfy_dir 没配置，无法定位工作流目录"
    dst = ensure_workflow_dir(cfg)
    if not dst:
        return 0, 0, 0, "无法创建工作流目录"
    mpath = _manifest_path(cfg)
    manifest, sources = _load_manifest_state(mpath)
    copied = updated = skipped = 0
    for rel, path in sorted(_bundled_workflow_items(cfg).items()):
        target = os.path.join(dst, *rel.split("/"))
        try:
            new_hash = _file_sha256(path)
        except OSError as exc:
            return copied, updated, skipped, "读取失败：%s（%s）" % (rel, exc)
        old_hash = manifest.get(rel)
        if not os.path.exists(target):
            if old_hash and respect_deletions:
                skipped += 1          # 用户删掉了之前铺的 → 尊重，不复活
                continue
            try:
                os.makedirs(os.path.dirname(target), exist_ok=True)
                shutil.copy2(path, target)
                copied += 1
                manifest[rel] = new_hash
                sources[rel] = "local"
            except OSError as exc:
                return copied, updated, skipped, "复制失败：%s（%s）" % (rel, exc)
            continue
        if old_hash and os.path.isfile(target):
            try:
                cur_hash = _file_sha256(target)
            except OSError:
                cur_hash = ""
            if cur_hash == old_hash and cur_hash != new_hash:
                if respect_deletions and sources.get(rel) == "remote":
                    skipped += 1      # 云端已同步过，不被本地旧包反向降级
                    continue
                try:
                    shutil.copy2(path, target)
                    updated += 1
                    manifest[rel] = new_hash
                    sources[rel] = "local"
                except OSError as exc:
                    return copied, updated, skipped, "更新失败：%s（%s）" % (rel, exc)
                continue
        skipped += 1                  # 用户原件 / 用户改过的版本：一律保留
    _save_manifest_state(mpath, manifest, sources)
    return copied, updated, skipped, "工作流目录：%s" % dst


def restore_workflows(cfg):
    """环境卡「恢复」：同步内置 UI 工作流（含补回被删的内置件）。

    同名用户原件/用户改过的版本不覆盖。返回 (写入数, 跳过数, 说明)。
    """
    copied, updated, skipped, msg = _sync_workflows(cfg, respect_deletions=False)
    if updated:
        msg += "（更新内置模板 %d 份）" % updated
    return copied + updated, skipped, msg


def auto_sync_workflows(cfg):
    """启动器启动时静默调用：只补**新增**内置模板 / 更新未被用户改过的内置模板。

    不复活用户手动删掉的内置件，不覆盖用户改过的版本，不碰用户自己的同名文件。
    返回 (新增数, 更新数, 说明)。
    """
    copied, updated, _skipped, msg = _sync_workflows(cfg, respect_deletions=True)
    return copied, updated, msg


def resolve_deploy_root(cfg, root):
    """把 部署清单 的 root 字段解析成实际目录。

    root 可能是：配置键名（"comfy_dir"/"ffmpeg_dir"，取 cfg 值）或绝对路径。
    """
    if not root:
        return ""
    if os.path.isabs(root):
        return root
    val = cfg.get(root, "")
    return str(val) if val else ""


