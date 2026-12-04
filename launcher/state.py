# -*- coding: utf-8 -*-
"""纯状态层：只放 dataclass 与纯函数，不 import tkinter / 业务模块。

控制器负责产生状态，视图只读状态渲染；这样状态迁移可以直接单测。
"""
from dataclasses import dataclass


@dataclass
class ServiceState:
    """ComfyUI 服务探测结果。"""

    alive: bool = False
    starting: bool = False
    own: bool = False          # 是否由本程序拉起（决定"停止服务"走句柄还是找进程）
    version: str = "?"
    gpu: str = ""


def parse_probe(d, *, own=False, starting=False, gpu=""):
    """把 /system_stats 的结果转成 ServiceState（纯函数）。

    d 为 None 表示 HTTP 没通，此时 gpu 传入 nvidia-smi 的兜底文本；
    d 有值时按 devices[0] 计算显存占用。
    """
    if d is None:
        return ServiceState(alive=False, starting=starting, own=own, gpu=gpu)

    dev = (d.get("devices") or [{}])[0] or {}
    total = dev.get("vram_total", 0) or 0
    free = dev.get("vram_free", 0) or 0
    return ServiceState(
        alive=True,
        starting=starting,
        own=own,
        version=(d.get("system") or {}).get("comfyui_version", "?"),
        gpu="显存 %.1f/%.1fG" % ((total - free) / 2 ** 30, total / 2 ** 30),
    )
