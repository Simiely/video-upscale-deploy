# -*- coding: utf-8 -*-
"""容器控件：深色直角面板。

不画阴影、不画圆角、不用 Canvas 叠层：一个带 1px 边框的 tk.Frame +
内容区 body，靠布局和间距表达层级。旧类名 RoundedFrame 保留为 Panel 的别名。
"""
import tkinter as tk

from ui.theme import S, CARD, BORDER, BG


class Panel(tk.Frame):
    """直角面板：1px 细边框 + 内部内容区 body。"""

    def __init__(self, master, *, fill=CARD, border=BORDER, radius=None,
                 outer=BG, pad=(8, 8), shadow=True, **kw):
        super().__init__(master, bg=fill, bd=0, highlightthickness=1,
                         highlightbackground=border, highlightcolor=border, **kw)
        self._fill, self._border = fill, border
        self.body = tk.Frame(self, bg=fill)
        self.body.pack(fill="both", expand=True,
                       padx=S(pad[0]), pady=S(pad[1]))

    def set_fill(self, fill):
        self._fill = fill
        self.body.configure(bg=fill)
        self.configure(bg=fill)

    def set_border(self, border):
        """只换描边色（用于"闪烁提示位置"这类不改变卡片配色的强调）。"""
        self._border = border
        self.configure(highlightbackground=border, highlightcolor=border)


# 兼容旧调用点（ui_kit 门面仍导出 RoundedFrame）
RoundedFrame = Panel