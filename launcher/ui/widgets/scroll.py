# -*- coding: utf-8 -*-
"""ScrollFrame —— 统一的「Canvas + 内嵌 Frame」滚动容器。

两种滚轮模式：
  * wheel="global"：鼠标进入时接管全局 <MouseWheel>，离开时释放（主舞台用）；
  * wheel="host"：绑在所属 Toplevel 上，返回 "break" 阻止继续冒泡（弹窗用）。

不碰业务，也不使用 bind_all 之外的其他全局状态。
"""
import tkinter as tk

from ui.theme import BG


class ScrollFrame(tk.Frame):
    """可滚动容器；内容放进 `.body`，滚动条按需显示。"""

    def __init__(self, parent, *, bg=BG, scrollbar=False, wheel="none", **kw):
        super().__init__(parent, bg=bg, **kw)
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)

        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.body = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window((0, 0), window=self.body, anchor="nw")

        self.scrollbar = None
        if scrollbar:
            self.scrollbar = tk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
            self.scrollbar.grid(row=0, column=1, sticky="ns")
            self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.body.bind("<Configure>", self._on_body_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)

        self._wheel_mode = wheel
        self._host = None
        self._host_bind_id = None
        self._global_bound = False
        if wheel == "global":
            self.canvas.bind("<Enter>", self._bind_global_wheel)
            self.canvas.bind("<Leave>", self._unbind_global_wheel)
        elif wheel == "host":
            self._host = self.winfo_toplevel()
            self._host_bind_id = self._host.bind("<MouseWheel>", self._on_wheel, add="+")
        self.bind("<Destroy>", self._on_destroy, add="+")

    # ---------------------------------------------------------------- 布局
    def _on_body_configure(self, _event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event):
        self.canvas.itemconfigure(self._win, width=event.width)

    # ---------------------------------------------------------------- 滚轮
    def _on_wheel(self, event):
        self.canvas.yview_scroll(int(-event.delta / 120), "units")
        if self._wheel_mode == "host":
            return "break"

    def _bind_global_wheel(self, _event=None):
        self.canvas.bind_all("<MouseWheel>", self._on_wheel)
        self._global_bound = True

    def _unbind_global_wheel(self, _event=None):
        self.canvas.unbind_all("<MouseWheel>")
        self._global_bound = False

    def _on_destroy(self, event):
        if event.widget is not self:
            return
        if self._host is not None and self._host_bind_id:
            try:
                self._host.unbind("<MouseWheel>", self._host_bind_id)
            except tk.TclError:
                pass
            self._host_bind_id = None
        if self._global_bound:
            try:
                self.canvas.unbind_all("<MouseWheel>")
            except tk.TclError:
                pass
            self._global_bound = False
