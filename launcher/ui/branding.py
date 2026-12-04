# -*- coding: utf-8 -*-
"""窗口图标：加载 assets/ 下打包好的 .ico。

源码运行与 PyInstaller 单文件两种场景的基准目录不同：
  * 源码：本文件在 launcher/ui/，assets 在上一级；
  * 打包：PyInstaller 把 datas 解到 sys._MEIPASS，assets 在它下面。
图标缺失或 Tk 不认这个格式时静默跳过 —— 图标只是装饰，绝不能拖累启动。
"""
import os
import sys


def asset_path(*parts):
    """定位随包资源：源码在 launcher/，打包在 sys._MEIPASS。"""
    base = getattr(sys, "_MEIPASS",
                   os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, *parts)


def apply_window_icon(root):
    """给主窗口换上 assets/launcher.ico（Windows 下同时作用于标题栏与任务栏）。"""
    path = asset_path("assets", "launcher.ico")
    if not os.path.isfile(path):
        return False
    try:
        root.iconbitmap(default=path)
        return True
    except Exception:          # 图标只是装饰：任何 Tk / 系统失败都不该拦住启动
        return False
