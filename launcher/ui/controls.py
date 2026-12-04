# -*- coding: utf-8 -*-
"""基础控件：按钮 / 导航项 / 下拉 / 胶囊 / 复选框 / 进度条。

全部 Canvas 自绘，只依赖 tkinter 与 ui.theme / ui.base。
"""
import tkinter as tk
from tkinter import font as tkfont

from ui.base import border_of, round_pts, swatch
from ui.theme import (
    S, f, BG, CARD, CARD2, BORDER, HOVER, TXT, TXT2,
    BLUE, DARKTX, MUTED, lighten,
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


# ---------------------------------------------------------------- 左导航项
class NavItem(tk.Frame):
    """左导航项：active 时左侧 3px 强调条 + CARD2 底。"""

    def __init__(self, master, text, command=None, *, color=BLUE, badge=None, outer=BG):
        super().__init__(master, bg=outer, height=S(36))
        self.pack_propagate(False)
        self._outer, self._active, self._cmd = outer, False, command
        self.bar = tk.Frame(self, width=S(3), bg=outer)
        self.bar.pack(side="left", fill="y", padx=(S(2), S(8)))
        self.sw = swatch(self, 20, color, outer=outer, radius=S(6))
        self.sw.pack(side="left", pady=S(8))
        self.lab = tk.Label(self, text=text, bg=outer, fg=TXT2, font=f(10), anchor="w")
        self.lab.pack(side="left", fill="x", expand=True, padx=(S(10), 0))
        self.badge = None
        if badge is not None:
            self.badge = tk.Label(self, text=str(badge), bg=BLUE, fg=DARKTX,
                                  font=f(8, True), padx=S(6), pady=0)
            self.badge.pack(side="right", padx=(0, S(8)))
        for w in (self, self.sw, self.lab, self.bar):
            w.bind("<Button-1>", self._click)
            w.bind("<Enter>", self._enter)
            w.bind("<Leave>", self._leave)
        self.configure(cursor="hand2")

    def _paint(self, bg, fg, bar):
        self.configure(bg=bg)
        self.bar.configure(bg=bar)
        self.sw.configure(bg=bg)
        self.lab.configure(bg=bg, fg=fg)

    def _enter(self, _=None):
        if not self._active:
            self._paint(CARD2, TXT, self._outer)

    def _leave(self, _=None):
        if not self._active:
            self._paint(self._outer, TXT2, self._outer)

    def _click(self, _=None):
        if self._cmd:
            self._cmd()

    def set_active(self, on):
        self._active = on
        if on:
            self._paint(CARD2, TXT, BLUE)
        else:
            self._paint(self._outer, TXT2, self._outer)


# ---------------------------------------------------------------- 内联下拉
class Dropdown(tk.Frame):
    """深色下拉：触发条 + 弹出式选项浮层（无边框 Toplevel）。

    v1.2.12 前是"就地展开"（面板 pack 在卡片里），每展开一次就把整张卡片撑高、
    上排高度跟着跳 —— 改为浮层后布局完全不动。旧结论"不用 Toplevel 免焦点问题"
    由 grab_set + wait_visibility 推翻，v1.2.10 的 ask_text 已验证这条路可靠。
    """

    def __init__(self, master, values, command=None, *, outer=BG, fill=CARD2,
                 placeholder="请选择", font=None, height=None, highlight=BLUE):
        super().__init__(master, bg=outer)
        self._values = list(values)
        self._cmd = command
        self._outer, self._fill, self._hl = outer, fill, highlight
        self._font = font or f(10)
        self._placeholder = placeholder
        self.value = None
        self._pop = None
        self._h = height if height is not None else S(36)
        self.trig = RButton(self, text=placeholder, command=self.toggle, stretch=True,
                            fill=fill, fg=TXT2, border=BORDER, align="w",
                            chevron=True, font=self._font, outer=outer, height=self._h,
                            padx=12)
        self.trig.pack(fill="x")

    def set_values(self, values, placeholder=None):
        self._values = list(values)
        if placeholder is not None:
            self._placeholder = placeholder
        if self.value not in self._values:
            self.value = None
            self.trig.set_text(self._placeholder)
            self.trig.set_fill(self._fill, TXT2, BORDER)
        if self._pop is not None and self._pop.winfo_exists():
            self._fill_panel()

    def set(self, value, notify=False):
        self.value = value
        self.trig.set_text(value if value else self._placeholder)
        self.trig.set_fill(self._fill, TXT if value else TXT2,
                           self._hl if value else BORDER)
        if notify and self._cmd:
            self._cmd(value)

    def toggle(self):
        if self._pop is not None and self._pop.winfo_exists():
            self._collapse()
        else:
            self._expand()

    def _expand(self):
        pop = tk.Toplevel(self)
        pop.overrideredirect(True)
        pop.configure(bg=BORDER)
        self._pop = pop
        self._fill_panel()
        pop.update_idletasks()
        x = self.trig.winfo_rootx()
        y = self.trig.winfo_rooty() + self.trig.winfo_height() + S(4)
        w = self.trig.winfo_width()
        h = pop.winfo_reqheight()
        if y + h > pop.winfo_screenheight() - S(8):        # 下方放不下就朝上弹
            y = max(S(8), self.trig.winfo_rooty() - h - S(4))
        pop.geometry("%dx%d+%d+%d" % (w, h, x, y))
        pop.deiconify()
        pop.wait_visibility()                     # grab 只对"已可见"的窗口生效
        pop.grab_set()                            # 浮层开着时所有点击都归它：
        pop.bind("<Escape>", lambda e: self._collapse())     # Esc 收起
        pop.bind("<FocusOut>", lambda e: self._collapse())   # 切去别的程序收起
        pop.bind("<Button-1>", lambda e: self._collapse())   # 点浮层空白处收起

    def _fill_panel(self):
        pop = self._pop
        for c in pop.winfo_children():
            c.destroy()
        inner = tk.Frame(pop, bg=CARD2)
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        wl = max(S(60), self.trig.winfo_width() - S(28))
        for v in self._values:
            row = tk.Label(inner, text=v, bg=CARD2, fg=TXT, font=self._font,
                           anchor="w", padx=S(12), pady=S(6), cursor="hand2",
                           wraplength=wl, justify="left")
            row.pack(fill="x")
            row.bind("<Enter>", lambda e, r=row: r.configure(bg=HOVER))
            row.bind("<Leave>", lambda e, r=row: r.configure(bg=CARD2))
            row.bind("<Button-1>", lambda e, v=v: self._choose(v))

    def _collapse(self):
        pop, self._pop = self._pop, None
        if pop is not None and pop.winfo_exists():   # 单线程 Tk，无需 try/except 兜销毁竞态
            pop.grab_release()
            pop.destroy()

    def _choose(self, v):
        self._collapse()
        self.set(v, notify=True)


# ---------------------------------------------------------------- 互斥胶囊 / 复选框 / 进度条
class ChipRow(tk.Frame):
    """一排互斥小胶囊（倍数 / 分辨率）。"""

    def __init__(self, master, values, command=None, *, outer=CARD, default=None,
                 fill=CARD2, on_fill=BLUE, font=None):
        super().__init__(master, bg=outer)
        self._cmd = command
        self.value = default if default in values else (values[0] if values else None)
        self._fill, self._on = fill, on_fill
        self._btns = {}
        for v in values:
            b = RButton(self, text=v, command=lambda v=v: self.set(v),
                        fill=(on_fill if v == self.value else fill),
                        fg=(DARKTX if v == self.value else TXT),
                        border="transparent" if v == self.value else BORDER,
                        font=font or f(10), outer=outer, stretch=True, pady=7)
            b.pack(side="left", fill="x", expand=True,
                   padx=(0, S(8)) if v != values[-1] else 0)
            self._btns[v] = b

    def set(self, v, notify=True):
        self.value = v
        for k, b in self._btns.items():
            if k == v:
                b.set_fill(self._on, DARKTX, "transparent")
            else:
                b.set_fill(self._fill, TXT, BORDER)
        if notify and self._cmd:
            self._cmd(v)

    def get(self):
        return self.value


class CheckBox(tk.Frame):
    """自绘复选框（圆角方框 + 勾）。"""

    def __init__(self, master, text, command=None, *, on=False, outer=CARD,
                 color=BLUE, font=None):
        super().__init__(master, bg=outer)
        self._on = bool(on)
        self._outer, self._color, self._cmd = outer, color, command
        self.box = tk.Canvas(self, width=S(16), height=S(16), bg=outer,
                             highlightthickness=0, bd=0)
        self.box.pack(side="left")
        self.lab = tk.Label(self, text=text, bg=outer, fg=TXT2, font=font or f(9))
        self.lab.pack(side="left", padx=(S(8), 0))
        for w in (self.box, self.lab):
            w.bind("<Button-1>", self._toggle)
            w.configure(cursor="hand2")
        self._paint()

    def _paint(self):
        self.box.delete("all")
        if self._on:
            self.box.create_polygon(round_pts(1, 1, S(15), S(15), S(4)), smooth=True,
                                    fill=self._color, outline="")
            self.box.create_line(S(4), S(8), S(7), S(11), S(12), S(4), fill=DARKTX,
                                 width=max(1, S(2)), capstyle="round", joinstyle="round")
        else:
            self.box.create_polygon(round_pts(1, 1, S(15), S(15), S(4)), smooth=True,
                                    fill=CARD2, outline=BORDER)

    def _toggle(self, _=None):
        self._on = not self._on
        self._paint()
        if self._cmd:
            self._cmd(self._on)

    def get(self):
        return self._on

    def set(self, v):
        self._on = bool(v)
        self._paint()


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
