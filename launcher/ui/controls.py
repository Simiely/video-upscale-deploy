# -*- coding: utf-8 -*-
"""基础控件：按钮 / 进度条。

全部 Canvas 自绘，只依赖 tkinter 与 ui.theme / ui.base。
"""
import tkinter as tk
from tkinter import font as tkfont

from ui.base import border_of, round_pts
from ui.theme import (
    S, f, BG, CARD, CARD2, BORDER, HOVER, TXT,
    BLUE, MUTED, lighten,
)


# ---------------------------------------------------------------- 圆角按钮 / 胶囊
class RButton(tk.Canvas):
    """自绘圆角按钮。stretch=True 时撑满父容器宽度；fill="transparent" 为幽灵按钮。"""

    def __init__(self, master, text="", command=None, *, fill=CARD2, fg=TXT,
                 hover=None, border=BORDER, radius=None, padx=None, pady=None,
                 font=None, outer=BG, stretch=False, align="center",
                 chevron=False, minwidth=0, state="normal", height=None):
        self._font = font or f(10)
        self._padx = S(padx if padx is not None else 14)
        self._pady = S(pady if pady is not None else 7)
        meas = tkfont.Font(font=self._font)
        tw = meas.measure(text)
        th = meas.metrics("linespace")
        w0 = max(tw + self._padx * 2 + (S(18) if chevron else 0), S(minwidth))
        h0 = height if height is not None else th + self._pady * 2
        super().__init__(master, width=w0, height=h0, bg=outer, highlightthickness=0, bd=0)
        self._w0, self._h0 = w0, h0
        self._fill, self._fg, self._border = fill, fg, border
        self._hover = hover if hover is not None else (
            lighten(fill, 0.10) if fill and fill != "transparent" else HOVER)
        self._r = radius if radius is not None else S(8)
        self._text, self._align, self._chevron = text, align, chevron
        self._cmd, self._state, self._stretch = command, state, stretch
        self._over = False
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)
        self._draw()

    # --- 对外 ---
    def set_text(self, text):
        self._text = text
        self._draw()

    def set_state(self, state):
        self._state = state
        self.configure(cursor="hand2" if state == "normal" and self._cmd else "arrow")
        self._draw()

    def set_fill(self, fill, fg=None, border=None):
        self._fill = fill
        if fg:
            self._fg = fg
        if border is not None:
            self._border = border
        self._hover = lighten(fill, 0.10) if fill and fill != "transparent" else HOVER
        self._draw()

    # --- 内部 ---
    def _size(self):
        w = self.winfo_width() if self._stretch else self._w0
        h = self.winfo_height() if self._stretch else self._h0
        if w <= 1:
            w = self._w0
        if h <= 1:
            h = self._h0
        return w, h

    def _on_enter(self, _=None):
        if self._state == "normal" and self._cmd:
            self._over = True
            self.configure(cursor="hand2")
            self._draw()

    def _on_leave(self, _=None):
        self._over = False
        self._draw()

    def _on_click(self, _=None):
        if self._state == "normal" and self._cmd:
            self._cmd()

    def _draw(self):
        w, h = self._size()
        self.delete("all")
        fill, fg = self._fill, self._fg
        border = border_of(self._border)
        if self._state == "disabled":
            if fill != "transparent":
                fill = CARD2
            fg = MUTED
        elif self._over:
            fill = self._hover
        if fill == "transparent":
            if border:
                self.create_polygon(round_pts(S(1), S(1), w - S(2), h - S(2), self._r),
                                    smooth=True, fill="", outline=border, width=1)
        else:
            self.create_polygon(round_pts(S(1), S(1), w - S(2), h - S(2), self._r),
                                smooth=True, fill=fill, outline=border or fill, width=1)
        tx = self._padx if self._align == "w" else w / 2
        self.create_text(tx, h / 2, text=self._text, fill=fg, font=self._font,
                         anchor=("w" if self._align == "w" else "center"))
        if self._chevron:
            cx, cy = w - S(14), h / 2
            self.create_line(cx - S(4), cy - S(2), cx, cy + S(2), cx + S(4), cy - S(2),
                             fill=fg if self._state == "normal" else MUTED,
                             width=max(1, S(2)), capstyle="round", joinstyle="round")


# ---------------------------------------------------------------- 进度条
class ProgressBar(tk.Canvas):
    """细长圆角进度条。"""

    def __init__(self, master, *, outer=CARD, track=CARD2, bar=BLUE, height=None):
        h = height if height is not None else S(8)
        super().__init__(master, height=h, bg=outer, highlightthickness=0, bd=0)
        self._track, self._bar = track, bar
        self.pct = 0.0
        self.bind("<Configure>", lambda e: self._draw())

    def set(self, pct):
        self.pct = max(0.0, min(100.0, float(pct)))
        self._draw()

    def _draw(self):
        w = self.winfo_width()
        h = self.winfo_height()
        if w <= 1 or h <= 1:
            return
        r = h / 2
        self.delete("all")
        self.create_polygon(round_pts(0, 0, w, h, r), smooth=True,
                            fill=self._track, outline=self._track)
        fw = int(w * self.pct / 100.0)
        if fw > 1:
            self.create_polygon(round_pts(0, 0, fw, h, r), smooth=True,
                                fill=self._bar, outline=self._bar)
