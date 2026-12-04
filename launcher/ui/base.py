# -*- coding: utf-8 -*-
"""UI 基础件：圆角几何与小号 Canvas 工厂。

只依赖 tkinter 与 ui.theme，不 import 任何业务模块。
"""
import tkinter as tk

from ui.theme import S, f, BG, DARKTX


# ---------------------------------------------------------------- 几何工具
def round_pts(x1, y1, x2, y2, r):
    """圆角矩形顶点串（配合 create_polygon(smooth=True) 使用）。"""
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    return [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]


def border_of(border):
    """把 None / "transparent" 归一成 Tk 能接受的描边色（否则 unknown color name）。"""
    if border in (None, "transparent"):
        return None
    return border


def swatch(master, size, color, *, outer=BG, radius=None, border=None):
    """小圆角色块（导航图标底座）。"""
    size = S(size)
    cv = tk.Canvas(master, width=size, height=size, bg=outer, highlightthickness=0, bd=0)
    r = radius if radius is not None else S(6)
    cv.create_polygon(round_pts(1, 1, size - 1, size - 1, r), smooth=True,
                      fill=color, outline=border or color, width=1)
    return cv


def swatch_text(master, size, color, text, *, outer=BG, radius=None, fg=DARKTX, font=None):
    """带文字的圆角色块（logo / 引擎头像）。"""
    cv = swatch(master, size, color, outer=outer, radius=radius)
    cv.create_text(size / 2, size / 2 + S(1), text=text, fill=fg,
                   font=font or f(12, True))
    return cv
