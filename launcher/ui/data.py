# -*- coding: utf-8 -*-
"""数据驱动组件：设置项列表与工作流详情。

这两块都是"把业务层给的数据铺成界面"，本身不判断语义。
"""
import tkinter as tk
from tkinter import font as tkfont
from tkinter import messagebox

from ui.controls import RButton
from ui.dialogs import HINTS, ask_text
from ui.theme import (
    S, f, CARD, BORDER, TXT, TXT2,
    BLUE, AMBER, TEAL, DARKTX,
)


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
    """左栏窄栏用的设置项列表：每项两行（标签行 + 值行），每项都能打开、都能改。

    数据驱动，界面不自己判断路径对不对 —— items 由 运行时.config_items() 给出：
      * note 非空 = 未就绪：值行整行转琥珀色，并把原因（缺 main.py 等）跟在路径后面；
      * 「打开」→ on_open(key)，怎么打开由业务层按类型决定；
      * 「修改」/ 点值行 → 弹输入框；保存后调 on_save(key, 新值)，
        返回错误串（写配置失败）时弹错误框且显示保持原样。
    """

    def __init__(self, master, items, *, outer=CARD, on_open=None, on_save=None):
        super().__init__(master, bg=outer)
        self._outer = outer
        self._items = []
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
        # 左栏可用宽 ≈ 206 - 卡片内边距。v1.2.22：以前写死 S(168)，比可用宽窄 30~40px，
        # 长路径被提前折断、还断在单词中间（…\Scripts\py + thon.exe）。改成按可用宽量着折、
        # 只在 \ / _ 之后断 —— 断点落在分隔符上，看起来才是"换行"而不是"被裁"。
        budget = S(190)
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


_INNER = "#1c202a"      # 卡片里的"内嵌面板"底色（比 CARD 深一档），只在本模块内部用


# 详情盒固定高度：实测六套内置方案最大 320（fv_4x / sv_max / mm_i2v），+16 冗余。
# 两个分支（未选择 / 选中）都用同一个固定盒 —— 右栏需求恒定，上排高度才定得下来（v1.2.12）。
WF_DETAIL_H = S(336)          # 详情盒**起始**高度（v1.2.22 起会按内容只增不减地长高）


class WorkflowDetail(tk.Frame):
    """右栏工作流详情：铺开所选方案的节点步骤 + 输入输出 + 两个动作按钮。

    渲染归到控件库的原因：它是纯界面拼装（内嵌面板 + 步骤列表 + 2×2 指标网格 +
    动作按钮），跟业务无关；主文件的位置要留给"装配 + 状态机"。

    数据全由业务层给，本类不判断任何语义：
      * wf        = 内置方案 dict（engine / name / desc / steps / inN / outN），可为 None
      * local_name= 本地加载的 .json 文件名，可为 None
        （两者只会有一个非空；都为空 = 还没选，显示引导文案）
      * engines   = 引擎元数据表（color / label），由主文件传入 —— 本模块不 import 业务代码
      * nodes     = 节点数（内置方案传 len(steps)，本地传解析出的节点数）
      * on_change = 内容变了（高度跟着变）时回调，供业务层重排上排高度
      * on_push   = 点「推送 / 加入队列」时回调，参数 to_queue（True = 入队）
      * on_load   = 点「加载到画布」时回调（v1.2.17：经桥接扩展载入 ComfyUI 画布，不执行）
      * on_alias  = 点「备注」时回调（v1.2.14，只对本地工作流显示；内置方案名是
                    精修过的文案，不允许改）
      * alias     = 备注名：显示名换成它，原名照旧出现在"已从本地加载"一行里
    """

    def __init__(self, master, *, engines, outer=CARD, nodes=None,
                 on_change=None, on_push=None, on_load=None, on_alias=None,
                 wf=None, local_name=None):
        super().__init__(master, bg=outer)
        self._engines = engines or {}
        self.on_change = on_change
        self.on_push = on_push
        self.on_load = on_load
        self.on_alias = on_alias
        self.nodes = nodes
        self.show(wf, local_name)

    def show(self, wf=None, local_name=None, nodes=None, alias=None):
        if nodes is not None:
            self.nodes = nodes
        for c in self.winfo_children():
            c.destroy()
        self.pack(fill="x", pady=(S(12), 0))
        box = tk.Frame(self, bg=BORDER, height=WF_DETAIL_H)
        box.pack(fill="x", pady=(S(12), 0))
        box.pack_propagate(False)          # 固定高：内容装不下由渲染断言兜底
        inner = tk.Frame(box, bg=_INNER)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        if wf is None and local_name is None:
            tk.Label(inner, text="选择一套内置工作流，或「加载 .json」选本地 ComfyUI 工作流，"
                                 "这里会显示它的节点与输入输出。",
                     bg=_INNER, fg=TXT2, font=f(9), anchor="w", justify="left",
                     wraplength=S(250)).pack(fill="x", padx=S(12), pady=S(12))
            self._changed()
            return

        pad = tk.Frame(inner, bg=_INNER)
        pad.pack(fill="x", padx=S(12), pady=S(10))

        # 头：名称（可换行）+ 徽标靠右
        head = tk.Frame(pad, bg=_INNER)
        head.pack(fill="x")
        if wf:
            meta = self._engines.get(wf.get("engine"), {})
            name, badge, bcol = wf["name"], meta.get("label", ""), meta.get("color", BLUE)
            desc, steps = wf["desc"], wf["steps"]
            inN, outN = wf["inN"], wf["outN"]
        else:
            name, badge, bcol = (alias or local_name), "本地", AMBER
            desc = "已从本地加载：%s" % local_name
            steps, inN, outN = [], "—", "—"
        tk.Label(head, text=badge, bg=bcol, fg=DARKTX, font=f(8, True),
                 padx=S(8), pady=S(1)).pack(side="right")
        tk.Label(head, text=name, bg=_INNER, fg=TXT, font=f(10, True), anchor="w",
                 justify="left", wraplength=S(200)).pack(side="left", fill="x", expand=True)

        # v1.2.22：wraplength 从 S(250) 放到 S(300) —— 右栏固定 S(360)，内层可用约 312px，
        # 原来窄了 60px，一句 261px 的描述被提前折行，末尾「。」孤零零占一行（看起来像被裁掉）。
        tk.Label(pad, text=desc, bg=_INNER, fg=TXT2, font=f(9), anchor="w",
                 justify="left", wraplength=S(300)).pack(fill="x", pady=(S(8), S(4)))

        steps_box = tk.Frame(pad, bg=_INNER)
        steps_box.pack(fill="x")
        for i, (node, io) in enumerate(steps, 1):
            r = tk.Frame(steps_box, bg=_INNER)
            r.pack(fill="x", pady=S(3))
            tk.Label(r, text=str(i), bg=bcol, fg=DARKTX, font=f(8, True),
                     width=2, padx=S(4), pady=0).pack(side="left")
            tk.Label(r, text=node, bg=_INNER, fg=TXT, font=f(9), anchor="w").pack(
                side="left", padx=(S(8), 0))
            if io:
                tk.Label(r, text=io, bg=_INNER, fg=TXT2, font=f(8)).pack(side="right")

        n = self.nodes if self.nodes is not None else len(steps)
        meta_row = tk.Frame(pad, bg=_INNER)     # 窄栏放不下 4 项横排 → 2×2 网格
        meta_row.pack(fill="x", pady=(S(10), S(4)))
        meta_row.columnconfigure(0, weight=1)
        meta_row.columnconfigure(1, weight=1)
        for i, (lab, val) in enumerate((("节点", str(n)), ("输入", inN),
                                        ("输出", outN), ("目标", "ComfyUI:8188"))):
            cell = tk.Frame(meta_row, bg=_INNER)
            cell.grid(row=i // 2, column=i % 2, sticky="w", pady=S(2))
            tk.Label(cell, text=lab + " ", bg=_INNER, fg=TXT2, font=f(8)).pack(side="left")
            tk.Label(cell, text=val, bg=_INNER, fg=TXT, font=f(8, True)).pack(side="left")

        # 动作按钮两行网格（v1.2.17：加「加载到画布」后 4 个按钮横排放不下——
        # AGENTS.md 规矩：平分宽不够就换行排布）。网格让每个按钮都吃满半行宽。
        acts = tk.Frame(pad, bg=_INNER)
        acts.pack(fill="x", pady=(S(10), 0))
        acts.columnconfigure(0, weight=1)
        acts.columnconfigure(1, weight=1)
        RButton(acts, text="推送到 ComfyUI", command=lambda: self._push(False),
                fill=TEAL, fg=DARKTX, border=None, outer=_INNER, font=f(9), pady=6,
                stretch=True).grid(row=0, column=0, sticky="ew", padx=(0, S(4)))
        RButton(acts, text="加入队列", command=lambda: self._push(True),
                fill="transparent", fg=TXT, border=BORDER, outer=_INNER,
                font=f(9), pady=6, stretch=True).grid(row=0, column=1, sticky="ew")
        load_btn = RButton(acts, text="加载到画布", command=self._load,
                           fill="transparent", fg=TXT, border=BORDER, outer=_INNER,
                           font=f(9), pady=6, stretch=True)
        if local_name and self.on_alias:
            # 「备注」（v1.2.14）：和「加载到画布」挤第二行，不给卡片加一行高度
            load_btn.grid(row=1, column=0, sticky="ew", padx=(0, S(4)), pady=(S(6), 0))
            RButton(acts, text="备注", command=self.on_alias,
                    fill="transparent", fg=TXT, border=BORDER, outer=_INNER,
                    font=f(9), pady=6, stretch=True).grid(row=1, column=1, sticky="ew",
                                                          pady=(S(6), 0))
        else:
            load_btn.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(S(6), 0))

        # v1.2.22：盒子高度按内容长，**只增不减**。
        # 原来写死 WF_DETAIL_H=336，「SeedVR2 · 极致 2160」实测要 367px → 第三行按钮被切掉，
        # 只剩一条上边框露在盒底（用户报的"UI 有被裁切的部分"就是这个）。
        # 只增不减：切回矮方案时不收缩，上排高度不会跟着来回跳（这正是当初写死的原因）。
        self.update_idletasks()
        need = inner.winfo_reqheight() + 2          # 上下边框各 1px
        if need > int(box.cget("height")):
            box.configure(height=need)
        self._changed()

    def _push(self, to_queue):
        if self.on_push:
            self.on_push(to_queue)

    def _load(self):
        if self.on_load:
            self.on_load()

    def _changed(self):
        if self.on_change:
            self.on_change()
