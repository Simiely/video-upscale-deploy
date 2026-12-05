# -*- coding: utf-8 -*-
"""数据驱动组件：设置项列表（v1.9.0 起只保留这一块）。"""
import tkinter as tk
from tkinter import font as tkfont
from tkinter import messagebox

from ui.dialogs import HINTS, ask_text
from ui.theme import S, f, CARD, TXT, TXT2, BLUE, AMBER


def wrap_at_separators(text, max_px, font_spec):
    """按路径分隔符折行，避免把文件名从中间切断。

    Tk 的 wraplength 只在**空格**处断词；一长串路径没有空格，它就会从任意字符处
    硬断 —— 实测 `C:\\AI\\ComfyUI\\.venv\\Scripts\\python.exe` 被切成
    `…\\Scripts\\py` + `thon.exe`，看起来就像"被裁掉一截"（v1.2.22 修）。
    这里先按 `\\` `/` `_` 切开再逐段拼接，量不到就换行，保证断点总在分隔符之后。
    """
    try:
        fm = tkfont.Font(font=font_spec)
    except tk.TclError:
        return text
    if fm.measure(text) <= max_px:
        return text
    parts, buf = [], ""
    for ch in text:                       # 手工切：分隔符留在段尾
        buf += ch
        if ch in "\\/_":
            parts.append(buf)
            buf = ""
    if buf:
        parts.append(buf)
    out, cur = [], ""
    for seg in parts:
        if cur and fm.measure(cur + seg) > max_px:
            out.append(cur)
            cur = seg
        else:
            cur += seg
    if cur:
        out.append(cur)
    return "\n".join(out)


class SettingsList(tk.Frame):
    """设置项列表：每项两行（标签行 + 值行），每项都能打开、都能改。

    items 由 运行时.config_items() 给出：
      * note 非空 = 未就绪：值行整行转琥珀色，并把原因（缺 main.py 等）跟在路径后面；
      * 「打开」→ on_open(key)，怎么打开由业务层按类型决定；
      * 「修改」/ 点值行 → 弹输入框；保存后调 on_save(key, 新值)，
        返回错误串（写配置失败）时弹错误框且显示保持原样。
    """

    def __init__(self, master, items, *, outer=CARD, on_open=None, on_save=None,
                 budget=None):
        super().__init__(master, bg=outer)
        self._outer = outer
        self._items = []
        self._budget = budget or S(190)
        self.on_open = on_open
        self.on_save = on_save
        self.set_items(items)

    def set_items(self, items):
        """整体重画。项数只有个位，重画比逐项打补丁可靠（也不用管哪项变了）。"""
        self._items = list(items)
        for w in self.winfo_children():
            w.destroy()
        for it in self._items:
            self._add_row(it)

    def _add_row(self, it):
        note = it.get("note", "")
        row = tk.Frame(self, bg=self._outer)
        row.pack(fill="x", pady=(S(6), 0))
        tk.Label(row, text=it["label"], bg=self._outer, fg=TXT2, font=f(8),
                 anchor="w").pack(side="left")
        # 先摆「修改」再摆「打开」：side="right" 从右往左排，视觉上才是「打开 修改」
        self._link(row, "修改", lambda k=it["key"]: self._edit(k))
        self._link(row, "打开", lambda k=it["key"]: self._call(self.on_open, k))

        line = tk.Frame(self, bg=self._outer)
        line.pack(fill="x")
        budget = self._budget
        shown = wrap_at_separators(it["value"], budget, f(8))
        if note:
            shown += "  ⚠️ " + note
        lab = tk.Label(line, text=shown,
                       bg=self._outer, fg=(AMBER if note else TXT), font=f(8), anchor="w",
                       justify="left", wraplength=budget + S(8), cursor="hand2")
        lab.pack(side="left", fill="x", expand=True)
        lab.bind("<Button-1>", lambda e, k=it["key"]: self._edit(k))
        lab.bind("<Enter>", lambda e, w=lab: w.configure(fg=BLUE))
        lab.bind("<Leave>", lambda e, w=lab, n=note: w.configure(fg=(AMBER if n else TXT)))

    def _link(self, parent, text, cmd):
        lab = tk.Label(parent, text=text, bg=self._outer, fg=TXT2, font=f(8), cursor="hand2")
        lab.pack(side="right", padx=(S(8), 0))
        lab.bind("<Enter>", lambda e, w=lab: w.configure(fg=BLUE))
        lab.bind("<Leave>", lambda e, w=lab: w.configure(fg=TXT2))
        lab.bind("<Button-1>", lambda e: cmd())

    def _call(self, fn, *args):
        if fn:
            fn(*args)

    def _edit(self, key):
        it = next((x for x in self._items if x["key"] == key), None)
        if it is None or not self.on_save:
            return
        new = ask_text(self.winfo_toplevel(), "修改 · " + it["label"], it["value"],
                       hint=HINTS.get(it["kind"], ""),
                       browse=it["kind"] if it["kind"] in ("dir", "file") else None)
        if new is None or new == it["value"]:      # 取消 / 没改动：什么都不做
            return
        err = self.on_save(key, new)
        if err:
            messagebox.showerror("保存失败", err, parent=self.winfo_toplevel())
