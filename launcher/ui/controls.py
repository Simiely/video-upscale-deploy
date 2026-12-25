# -*- coding: utf-8 -*-
"""基础控件：原生 Tk 按钮 + 直角进度条。

按钮直接用 tk.Button（保留键盘触发、焦点与原生按下反馈），不再用 Canvas 自绘；
配色只负责深色主题，形状全部交给 Tk 原生控件与直角边框。
"""
import tkinter as tk
from tkinter import font as tkfont

from ui.theme import (
    S, f, CARD2, BORDER, HOVER, TXT, TXT2, BLUE, DARKTX, MUTED, DISABLED, lighten,
)


class RButton(tk.Button):
    """深色主题的 tk.Button 薄封装，兼容旧调用参数。

    stretch=True 只作为布局提示（调用方照旧 pack(fill="x", expand=True)）；
    minwidth 用 padx 折算成最小像素宽度；set_text / set_state / set_fill 保留。
    """

    def __init__(self, master, text="", command=None, *, fill=CARD2, fg=TXT,
                 hover=None, border=BORDER, radius=None, padx=None, pady=None,
                 font=None, outer=None, stretch=False, align="center",
                 chevron=False, minwidth=0, state="normal", height=None):
        self._font = font or f(10)
        self._padx = S(padx if padx is not None else 14)
        self._pady = S(pady if pady is not None else 6)
        self._outer = outer
        self._fill = fill
        self._fg = fg
        self._border = border
        self._hover = hover
        self._text = text
        self._state = state
        self._cmd = command
        self._minwidth = S(minwidth)
        self._chevron = chevron
        self._stretch = stretch
        self._align = align
        self._update_metrics()
        bg = self._resolve_bg(fill)
        border_col = border if border not in (None, "transparent") else bg
        super().__init__(
            master, text=text, command=command, font=self._font,
            bg=bg, fg=fg, activebackground=self._hover_bg(),
            activeforeground=fg, disabledforeground=DISABLED,
            relief="flat", bd=0, highlightthickness=1,
            highlightbackground=border_col, highlightcolor=BLUE,
            padx=self._btn_padx, pady=self._pady,
            anchor="w" if align == "w" else "center",
            takefocus=True, state=state,
        )

    # --- 兼容旧接口 ---
    def set_text(self, text):
        self._text = text
        self.configure(text=text)
        self._update_metrics()
        self.configure(padx=self._btn_padx)

    def set_state(self, state):
        self._state = state
        self.configure(state=state)

    def set_fill(self, fill, fg=None, border=None):
        self._fill = fill
        if fg:
            self._fg = fg
        if border is not None:
            self._border = border
        border_col = self._border if self._border not in (None, "transparent") else self._resolve_bg(fill)
        self.configure(bg=self._resolve_bg(fill), fg=self._fg,
                       activebackground=self._hover_bg(),
                       activeforeground=self._fg, highlightbackground=border_col)

    # --- 内部 ---
    def _resolve_bg(self, fill):
        if fill == "transparent":
            return self._outer or self.master.cget("bg")
        return fill

    def _hover_bg(self):
        if self._hover:
            return self._hover
        bg = self._resolve_bg(self._fill)
        return lighten(bg, 0.10) if bg and bg != "transparent" else HOVER

    def _update_metrics(self):
        meas = tkfont.Font(font=self._font)
        tw = meas.measure(self._text)
        th = meas.metrics("linespace")
        extra = S(18) if self._chevron else 0
        self._w0 = max(tw + self._padx * 2 + extra, self._minwidth)
        self._h0 = th + self._pady * 2
        if self._minwidth:
            self._btn_padx = max(self._padx, (self._minwidth - tw - extra) // 2)
        else:
            self._btn_padx = self._padx


class LinkButton(tk.Button):
    """文字链接样式的原生 tk.Button：外观像标签，但可 Tab 聚焦、空格/回车触发。"""

    def __init__(self, master, text, command=None, *, fg=TXT2, hover=TXT,
                 bg=None, font=None, padx=2, pady=0):
        base_bg = bg if bg is not None else master.cget("bg")
        super().__init__(
            master, text=text, command=command, font=font or f(9),
            bg=base_bg, fg=fg, activebackground=base_bg, activeforeground=hover,
            relief="flat", bd=0, highlightthickness=1,
            highlightbackground=base_bg, highlightcolor=BLUE,
            padx=S(padx), pady=S(pady), cursor="hand2", takefocus=True,
            disabledforeground=DISABLED,
        )
        self._fg, self._hover = fg, hover
        self.bind("<Enter>", lambda _e: self.configure(fg=self._hover))
        self.bind("<Leave>", lambda _e: self.configure(fg=self._fg))

    def set_text(self, text):
        self.configure(text=text)

    def set_fg(self, fg, hover=None):
        self._fg, self._hover = fg, hover or fg
        self.configure(fg=fg, activeforeground=self._hover)


class ProgressBar(tk.Canvas):
    """细长直角进度条。"""

    def __init__(self, master, *, outer=CARD2, track=CARD2, bar=BLUE, height=None):
        h = height if height is not None else S(6)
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
        self.delete("all")
        self.create_rectangle(0, 0, w, h, fill=self._track, outline=self._track)
        fw = int(w * self.pct / 100.0)
        if fw > 0:
            self.create_rectangle(0, 0, fw, h, fill=self._bar, outline=self._bar)