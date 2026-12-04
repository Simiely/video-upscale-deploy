# -*- coding: utf-8 -*-
"""弹窗：模态文本输入。"""
import os
import tkinter as tk
from tkinter import filedialog

from ui.controls import RButton, ChipRow
from ui.theme import S, f, CARD, CARD2, BORDER, TXT, TXT2, BLUE, DARKTX


def center_on_parent(win, parent):
    """把弹窗摆到父窗口中间；父窗口还没映射时退回屏幕左上偏中。"""
    try:
        win.update_idletasks()
        pw, ph = parent.winfo_width(), parent.winfo_height()
        if pw > 1 and ph > 1:
            win.geometry("+%d+%d" % (parent.winfo_rootx() + (pw - win.winfo_reqwidth()) // 2,
                                     parent.winfo_rooty() + (ph - win.winfo_reqheight()) // 3))
            return
    except Exception:
        pass      # 拿不到父窗口几何（启动瞬间 / 已销毁）：退回默认位置即可，
                  # 弹窗只是"位置差点"，不值得为它中断保存流程
    win.geometry("+%d+%d" % (S(320), S(220)))


HINTS = {
    "dir": "填完整的目录路径，也可以点「浏览…」选一个。保存后立即生效，并写回程序同目录的"
           "「启动器配置.json」。",
    "file": "填完整的文件路径，也可以点「浏览…」选一个。",
    "url": "填服务地址，例如 http://127.0.0.1:8188。",
}


def ask_text(parent, title, value="", *, hint="", browse=None):
    """模态输入弹窗（输入框 + 可选「浏览…」+ 取消/保存）。返回新文本，取消返回 None。

    browse: "dir" 选目录 / "file" 选文件 / None 纯文本。
    返回前会把首尾空白和误粘的引号去掉 —— Windows 上「复制为路径」带着双引号，
    直接拿去拼 PATH 会得到一条不存在的路径。
    """
    top = tk.Toplevel(parent)
    top.title(title)
    top.configure(bg=CARD)
    top.resizable(False, False)

    box = tk.Frame(top, bg=CARD)
    box.pack(fill="both", expand=True, padx=S(18), pady=S(16))
    tk.Label(box, text=title, bg=CARD, fg=TXT, font=f(10, True), anchor="w").pack(fill="x")
    if hint:
        tk.Label(box, text=hint, bg=CARD, fg=TXT2, font=f(8), anchor="w", justify="left",
                 wraplength=S(400)).pack(fill="x", pady=(S(4), S(10)))

    row = tk.Frame(box, bg=CARD)
    row.pack(fill="x")
    var = tk.StringVar(value=value or "")
    ent = tk.Entry(row, textvariable=var, bg=CARD2, fg=TXT, font=f(10), width=46,
                   insertbackground=TXT, relief="flat", highlightthickness=1,
                   highlightbackground=BORDER, highlightcolor=BLUE)
    ent.pack(side="left", fill="x", expand=True, ipady=S(6))

    def _browse():
        cur = var.get().strip().strip('"')
        kw = {"parent": top}
        if os.path.isdir(cur):
            kw["initialdir"] = cur
        elif os.path.dirname(cur) and os.path.isdir(os.path.dirname(cur)):
            kw["initialdir"] = os.path.dirname(cur)      # 文件项：从它所在目录开始
        p = (filedialog.askdirectory(**kw) if browse == "dir"
             else filedialog.askopenfilename(**kw))
        if p:
            var.set(os.path.normpath(p))                 # 统一成反斜杠，别混用 / 与 \

    if browse:
        RButton(row, text="浏览…", command=_browse, fill=CARD2, fg=TXT, outer=CARD,
                font=f(9), pady=6).pack(side="left", padx=(S(8), 0))

    got = {"v": None}

    def _save(_=None):
        got["v"] = var.get().strip().strip('"')
        top.destroy()

    btns = tk.Frame(box, bg=CARD)
    btns.pack(fill="x", pady=(S(14), 0))
    RButton(btns, text="取消", command=top.destroy, fill=CARD2, fg=TXT2, outer=CARD,
            font=f(9), pady=7, stretch=True).pack(side="left", fill="x", expand=True)
    RButton(btns, text="保存", command=_save, fill=BLUE, fg=DARKTX, border=None,
            outer=CARD, font=f(9, True), pady=7, stretch=True).pack(
                side="left", fill="x", expand=True, padx=(S(8), 0))

    ent.bind("<Return>", _save)
    top.bind("<Escape>", lambda e: top.destroy())
    top.protocol("WM_DELETE_WINDOW", top.destroy)
    center_on_parent(top, parent.winfo_toplevel())
    ent.focus_set()
    ent.selection_range(0, "end")
    top.grab_set()                     # 模态：弹窗期间不许再点主窗口（否则可能改到一半又点开一个）
    parent.wait_window(top)            # 等它关；期间 Tk 继续跑事件循环，root.after 心跳不受影响
    return got["v"]


def ask_advanced(parent, title, rows, out_value="", accent=BLUE):
    """高级参数弹窗：若干组胶囊 + 输出子目录。返回 (选择, 输出目录)，取消返回 None。

    rows: [(标签, 选项列表, 当前值)]，例如 ("放大倍数（scale）", ["跟随","2x"], "跟随")。
    所有选项默认「跟随」= 不改工作流 JSON。
    """
    top = tk.Toplevel(parent)
    top.title(title)
    top.configure(bg=CARD)
    top.resizable(False, False)

    box = tk.Frame(top, bg=CARD)
    box.pack(fill="both", expand=True, padx=S(18), pady=S(16))
    tk.Label(box, text=title, bg=CARD, fg=TXT, font=f(10, True), anchor="w").pack(fill="x")
    tk.Label(box, text="默认「跟随」= 完全不动工作流 JSON；只有改成具体值才会写回后再推送。",
             bg=CARD, fg=TXT2, font=f(8), anchor="w", justify="left",
             wraplength=S(360)).pack(fill="x", pady=(S(4), S(12)))

    chips = []
    for label, options, current in rows:
        tk.Label(box, text=label, bg=CARD, fg=TXT2, font=f(9), anchor="w").pack(fill="x")
        chip = ChipRow(box, options, outer=CARD, default=current or options[0],
                       on_fill=accent)
        chip.pack(fill="x", pady=(S(6), S(12)))
        chips.append(chip)

    tk.Label(box, text="输出子目录（filename_prefix 前缀，留空跟随）",
             bg=CARD, fg=TXT2, font=f(9), anchor="w").pack(fill="x")
    var = tk.StringVar(value=out_value or "")
    ent = tk.Entry(box, textvariable=var, bg=CARD2, fg=TXT, font=f(10),
                   insertbackground=TXT, relief="flat", highlightthickness=1,
                   highlightbackground=BORDER, highlightcolor=accent)
    ent.pack(fill="x", ipady=S(6), pady=(S(6), 0))

    got = {"v": None}

    def _save(_=None):
        got["v"] = ([c.value for c in chips], var.get().strip().strip('"').strip("/\\"))
        top.destroy()

    btns = tk.Frame(box, bg=CARD)
    btns.pack(fill="x", pady=(S(14), 0))
    RButton(btns, text="取消", command=top.destroy, fill=CARD2, fg=TXT2, outer=CARD,
            font=f(9), pady=7, stretch=True).pack(side="left", fill="x", expand=True)
    RButton(btns, text="确定", command=_save, fill=accent, fg=DARKTX, border=None,
            outer=CARD, font=f(9, True), pady=7, stretch=True).pack(
                side="left", fill="x", expand=True, padx=(S(8), 0))

    ent.bind("<Return>", _save)
    top.bind("<Escape>", lambda e: top.destroy())
    top.protocol("WM_DELETE_WINDOW", top.destroy)
    center_on_parent(top, parent.winfo_toplevel())
    ent.focus_set()
    top.grab_set()
    parent.wait_window(top)
    return got["v"]
