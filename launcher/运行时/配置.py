# -*- coding: utf-8 -*-
"""启动自检、部署脚本配置对照、设置项的展示 / 修改 / 打开。

界面层只负责画：这些是路径 / JSON / 进程环境逻辑，跟 tkinter 无关。
依赖 `运行时.基础`（NO_WINDOW），不反向依赖界面。
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import webbrowser

from 运行时.基础 import NO_WINDOW

# ================================================================ 启动自检：真实检测
# 把路径"打印"出来不等于"检查过"：路径拼错了、盘符变了、目录建了但里面是空的 ——
# 打印出来都一样好看。所以这里逐项**真的去查**，而且查到"能力级"而不是"目录级"：
# 目录在、但 ComfyUI 没克隆完（缺 main.py）、部署脚本没铺进去（缺引擎子目录），
# 是最常见的半成品状态；只看目录在不在，就会给出假绿灯。
# 自检表：配置键 → 日志里的名字 → 必须存在的子项 → PATH 上可替代的可执行名（空＝无）
STARTUP_PROBES = (
    ("comfy_dir", "ComfyUI 目录", ("main.py",), ""),
    ("comfy_py", "ComfyUI Python", (), ""),
    ("deploy_root", "部署脚本目录", ("02-FlashVSR", "03-SeedVR2"), ""),
    ("ffmpeg_dir", "ffmpeg", ("ffmpeg.exe",), "ffmpeg"),
    ("input_dir", "输入目录", (), ""),
    ("output_dir", "输出目录", (), ""),
)
_PROBE_BY_KEY = {p[0]: p for p in STARTUP_PROBES}


def _alt_hint(spec):
    """本目录里缺东西时，提一句系统 PATH 上是否另有一份（好照着拷过去）。"""
    found = shutil.which(spec[3]) if spec[3] else None
    return "（系统 PATH 上有：%s）" % found if found else ""


def probe_path(cfg, key):
    """真实检测配置里的某一项，返回 (路径, 是否就绪, 缺什么)。

    "缺什么"为空串表示就绪，否则是一句能照着做的话（"路径不存在" / "缺 main.py"）。
    不在自检表里的键（如服务地址）无从检测，一律按就绪处理。
    """
    path = str(cfg.get(key, "") or "")
    spec = _PROBE_BY_KEY.get(key)
    if spec is None:
        return path, True, ""
    if not path:
        return path, False, "未配置"
    if not os.path.exists(path):
        return path, False, "路径不存在" + _alt_hint(spec)
    for need in spec[2]:
        if not os.path.exists(os.path.join(path, need)):
            return path, False, "缺 " + need + _alt_hint(spec)
    return path, True, ""


def probe_line(cfg, key):
    """单项自检，返回 (文本, 着色标签) —— 与启动日志同一格式，改完设置当场复用它。"""
    spec = _PROBE_BY_KEY.get(key)
    label = spec[1] if spec else key
    path, ok, miss = probe_path(cfg, key)
    return ("  %s : %s %s" % (label, path, "✅" if ok else "⚠️ " + miss),
            "ok" if ok else "warn")


def startup_lines(cfg):
    """逐项真实检测，返回可直接写进日志的 [(文本, 着色标签)]。"""
    lines = [probe_line(cfg, key) for key, _label, _needs, _exe in STARTUP_PROBES]
    lines += config_drift_lines(cfg)          # 两套配置打架时补一句"为什么红"
    return lines


# ================================================================ 部署脚本 ↔ 启动器配置 一致性
# 这个仓库有两套路径配置，互不读取（2026-10-30 核实：launcher 里除注释外没有任何地方引用 common.ps1）：
#   · `common.ps1` 顶部的 `$Global:UPSCALE_ROOT` / `UPSCALE_IO` —— 决定 .ps1 把环境装到哪；
#   · 启动器的 `CONFIG["comfy_dir"] / input_dir / output_dir` —— 决定它去哪找。
# 改了 ps1 的盘符，启动自检只会变红，却不说"为什么红"。这里把两边读出来比一比。
# 注意：**只提示，不自动改任何一边** —— 谁是权威由用户决定。
PS_VARS = ("UPSCALE_ROOT", "UPSCALE_IO")


def ps_config_paths(cfg, path=None):
    """读 `common.ps1` 顶部的两个路径变量。文件不存在/读不动时返回 {}。"""
    p = path or os.path.join(str((cfg or {}).get("deploy_root", "") or ""), "common.ps1")
    try:
        with open(p, encoding="utf-8-sig") as fh:      # 该文件带 BOM
            text = fh.read()
    except OSError:
        return {}
    out = {}
    for name in PS_VARS:
        m = re.search(r"^\s*\$Global:%s\s*=\s*'([^']*)'" % name, text, re.M)
        if m:
            out[name] = m.group(1).strip().rstrip("\\/")
    return out


def _under(base, path):
    """path 是否在 base 之下（同盘同目录前缀；大小写不敏感，Windows 语义）。"""
    try:
        b = os.path.normcase(os.path.abspath(base)).rstrip("\\/")
        p = os.path.normcase(os.path.abspath(path))
    except (TypeError, ValueError):
        return True                                    # 路径怪就别报警，宁缺毋滥
    return p == b or p.startswith(b + os.sep)


def config_drift_lines(cfg):
    """两套配置打架时给 [(提示, "warn")]，一致或读不到 ps1 时返回 []。"""
    ps = ps_config_paths(cfg)
    if not ps:
        return []
    cfg = cfg or {}
    out = []

    root, comfy = ps.get("UPSCALE_ROOT"), str(cfg.get("comfy_dir") or "")
    if root and comfy and not _under(root, comfy):
        out.append(("[注意] common.ps1 的 UPSCALE_ROOT=%s 与启动器 comfy_dir=%s 不同处 —— "
                    "脚本会把环境装到前者，启动器却去后者找" % (root, comfy), "warn"))

    io_dir = ps.get("UPSCALE_IO")
    for key, label in (("input_dir", "输入目录"), ("output_dir", "输出目录")):
        val = str(cfg.get(key) or "")
        if io_dir and val and not _under(io_dir, val):
            out.append(("[注意] common.ps1 的 UPSCALE_IO=%s 与启动器%s=%s 不同处"
                        % (io_dir, label, val), "warn"))
    return out


# ================================================================ 设置项：展示 / 修改
# 设置区既要"看得见"（打开）也要"改得动"（修改），这两件事的**数据与语义**都在这里，
# 界面层只负责画。分开的原因：这些都是路径 / JSON / 进程环境逻辑，跟 tkinter 无关。
# 每项 = (配置键, 界面上的名字, 类型)。类型决定「浏览…」弹什么、以及怎么"打开"：
#   dir  → 选目录 / 资源管理器打开目录
#   file → 选文件 / 资源管理器打开并选中
#   url  → 纯文本     / 浏览器打开
CONFIG_FIELDS = (
    ("comfy_dir",   "ComfyUI 目录",    "dir"),
    ("comfy_py",    "ComfyUI Python",  "file"),
    ("deploy_root", "部署脚本目录",     "dir"),
    ("ffmpeg_dir",  "ffmpeg 目录",      "dir"),
    ("input_dir",   "输入目录",         "dir"),
    ("output_dir",  "输出目录",         "dir"),
    ("comfy_url",   "服务地址",         "url"),
)


def field_label(key):
    """配置键 → 界面上显示的名字（不认识就原样返回键名）。"""
    return next((lab for k, lab, _t in CONFIG_FIELDS if k == key), key)


def field_kind(key):
    """配置键 → 类型（dir / file / url）；不在表里的按目录处理。"""
    return next((t for k, _lab, t in CONFIG_FIELDS if k == key), "dir")


def config_items(cfg):
    """设置面板要的数据：路径、显示名、类型、实测结论（note 空串＝就绪）。

    实测结论直接来自 probe_path —— 设置面板与启动日志因此共用同一份判断，
    不存在"日志说缺失、面板说就绪"这种两边不一致。
    """
    out = []
    for key, label, kind in CONFIG_FIELDS:
        path, ok, miss = probe_path(cfg, key)
        out.append({"key": key, "label": label, "value": path, "kind": kind,
                    "note": "" if ok else miss})
    return out


def save_config(path, updates):
    """把若干配置键合并写回 JSON；成功返回 None，失败返回原因串。

    **合并而非覆盖**：文件里原有的其它键（`_说明`、用户自己加的备注）都保留 ——
    启动器只该改用户点过的那几项，不该把「只保留需要改的键」的配置文件越写越满。
    """
    data = {}
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
            if not isinstance(data, dict):
                data = {}
        except Exception as e:
            return "读取现有配置失败：%s" % e
    data.update(updates)
    target_dir = os.path.dirname(os.path.abspath(path)) or "."
    tmp = ""
    try:
        fd, tmp = tempfile.mkstemp(dir=target_dir, prefix=".启动器配置.",
                                   suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())       # 先落盘再换名，断电不会留下半截 JSON
        os.replace(tmp, path)
    except Exception as e:
        if tmp:
            try:
                os.unlink(tmp)
            except OSError:
                pass      # 临时文件可能已被 replace 或创建失败
        return "写入配置失败：%s" % e
    return None


def open_path(kind, path):
    """按类型打开：url→浏览器、file→选中该文件、dir→打开目录。返回 False＝路径不存在。"""
    path = str(path or "")
    if not path:
        return False
    if kind == "url":
        webbrowser.open(path)
        return True
    if kind == "file" and os.path.isfile(path):
        # /select, 必须与路径分成两个参数；且 explorer 只认反斜杠路径
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)],
                         creationflags=NO_WINDOW)
        return True
    if os.path.isdir(path):
        os.startfile(path)
        return True
    return False
