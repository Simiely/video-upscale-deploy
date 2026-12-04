# -*- coding: utf-8 -*-
"""运行时最小底座：子进程标记、本机 HTTP、输入校验、体积格式化。

本文件处在依赖最底层：只用标准库，**不 import 同包其它模块，也不 import 业务代码**；
包内其余子模块都允许从这里取名，反向不行。
"""
import json
import os
import subprocess
import urllib.request

# ================================================================ 子进程：别弹黑窗
# 关键：本程序打包成 exe 时是「无控制台窗口」（console=False）的 GUI 程序。
# 这种程序里 spawn 控制台子进程（powershell / nvidia-smi / ComfyUI 的 python）时，
# Windows 默认会**给子进程新开一个控制台窗口**，表现为每次调用都"闪一下黑窗"。
# 探测线程每 5 秒跑一次 nvidia-smi —— 桌面于是就不停闪窗。
# （v1.2.5 实测复现：不加标记时 3/3 都弹出可见控制台窗口，加上后 0/3。）
# 所有子进程一律带上它。
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def ps_quote(s):
    """PowerShell 单引号字面量转义。"""
    return "'" + str(s).replace("'", "''") + "'"


# ================================================================ 本机 HTTP（绕代理）
# Clash 之类会把 127.0.0.1 也代理掉，探测本机 ComfyUI 会拿到 502；
# 所以必须用空 ProxyHandler 的 opener，**不能用 urllib.request.urlopen**。
NO_PROXY_OP = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def http_json(url, timeout=3):
    """取 JSON 并解析；任何失败都返回 None，调用方据此判定"没起来"。"""
    try:
        with NO_PROXY_OP.open(url, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def http_post_json(url, obj, timeout=10):
    """POST 一个 JSON；成功返回 None，失败返回错误字符串（便于日志给出原因）。

    同样走 NO_PROXY_OP —— 否则 127.0.0.1 会被 Clash 代理掉、拿到 502。
    """
    try:
        req = urllib.request.Request(
            url, data=json.dumps(obj).encode("utf-8"),
            headers={"Content-Type": "application/json"})
        with NO_PROXY_OP.open(req, timeout=timeout) as resp:
            resp.read()
        return None
    except Exception as e:
        return repr(e)


def check_input(path, name="输入"):
    """批量任务的输入校验：返回 (路径, 错误文案)。错误文案为空串表示可用。"""
    p = str(path or "").strip().strip('"')
    if not p:
        return "", "请先选择 %s 的输入视频 / 文件夹" % name
    if not os.path.exists(p):
        return p, "路径不存在：%s" % p
    return p, ""


def human_size(n):
    """字节 → 人类可读。UI 与日志共用同一套口径，别各写一份。

    口径按 AGENTS 约定：**1 GB = 10⁹ 字节**（HuggingFace 口径），KB/MB 同理走 10³/10⁶。
    Windows 资源管理器显示的是 GiB（2³⁰），同一个文件会小约 7%：
    20.97 GB（本函数）＝ 19.53 GiB（资源管理器）。所以界面读数与手册、HF 页面能对上，
    只是跟资源管理器对不上 —— 看到"少了 1.4 GB"时先换算单位，别以为下漏了。
    """
    if not n:
        return "-"
    if n >= 10 ** 9:
        return "%.2f GB" % (n / 1e9)
    if n >= 10 ** 6:
        return "%.0f MB" % (n / 1e6)
    if n >= 10 ** 3:
        return "%.0f KB" % (n / 1e3)
    return "%d B" % n
