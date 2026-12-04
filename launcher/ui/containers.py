# -*- coding: utf-8 -*-
"""容器控件：圆角卡片。"""
import tkinter as tk

from ui.base import round_pts
from ui.theme import S, CARD, BORDER, BG


class RoundedFrame(tk.Frame):
    """圆角卡片：Canvas 画底（阴影 + 描边 + 填充），body 承载内容。"""

    def __init__(self, master, *, fill=CARD, border=BORDER, radius=None,
                 outer=BG, pad=(5, 5), shadow=True, **kw):
        super().__init__(master, bg=outer, **kw)
        self._fill, self._border, self._outer = fill, border, outer
        self._r = radius if radius is not None else S(12)
        self._shadow = shadow
        self.cv = tk.Canvas(self, bg=outer, highlightthickness=0, bd=0)
        self.cv.place(x=0, y=0, relwidth=1, relheight=1)
        inset = self._r
        self.body = tk.Frame(self, bg=fill)
        self.body.pack(fill="both", expand=True,
                       padx=(inset + S(pad[0]), inset + S(pad[0])),
                       pady=(inset + S(pad[1]), inset + S(pad[1])))
        self.bind("<Configure>", self._redraw)

    def set_fill(self, fill):
        self._fill = fill
        self.body.configure(bg=fill)
        self.cv.delete("all")
        self._redraw()

    def set_border(self, border):
        """只换描边色（用于"闪烁提示位置"这类不改变卡片配色的强调）。"""
        self._border = border
        self._redraw()

    def _redraw(self, e=None):
        w = self.winfo_width()
        h = self.winfo_height()
        if w <= 1 or h <= 1:
            return
        cv = self.cv
        cv.delete("all")
        r = self._r
        if self._shadow:
            # 用 stipple 近似半透明阴影（tk 无 alpha 通道）
            cv.create_polygon(round_pts(S(2), S(3), w - S(1), h - S(1), r),
                              smooth=True, fill="#000000", outline="", stipple="gray25")
            cv.create_polygon(round_pts(S(1), S(5), w - S(1), h - S(1), r),
                              smooth=True, fill="#000000", outline="", stipple="gray12")
        cv.create_polygon(round_pts(S(1), S(1), w - S(2), h - S(2), r),
                          smooth=True, fill=self._fill, outline=self._border, width=1)
