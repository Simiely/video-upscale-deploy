# -*- coding: utf-8 -*-
"""部署卡 —— App 的「缺失与部署」界面 mixin。

只负责画卡片/弹窗、探测清单、把进度写到对应行；安装/下载/恢复进程由
`controllers.deploy.DeployController` 跑。依赖方向：主程序 → 部署卡 → 部署下载 /
部署清单 / ui_kit；本模块不 import 主程序或控制器，只通过 self.* 用 App 已建好的东西。

配置的接法：本模块的 CONFIG 与主程序是**同一个字典**——
主程序启动时执行 `部署卡.CONFIG = CONFIG` 注入引用。

注意：self.log / self.root / self.deploy / self._deploy_row_cells 等都由主文件的
App 提供，本类只作为 App 的基类参与拼装 —— pylint 看不到这层关系会对 no-member
误报，故在类级关闭该检查（真实成员在 App.__init__ 与 _build_deploy_card 里定义）。
"""
import tkinter as tk

import 部署清单 as dl
import 部署下载 as dw
import 运行时 as rt
from ui_kit import (S, f, BG, CARD, CARD2, BORDER, TXT, TXT2, BLUE, AMBER,
                    RoundedFrame, RButton, ScrollFrame, swatch_text)

# 主程序启动时注入同一字典（见模块 docstring）；这里给空壳只为 import 时不炸
CONFIG = {}


def _size_text(status, expect, actual):
    """大小列的显示口径。

    · 就绪 / 不完整 → 磁盘上的**实际占用**（目录递归合计，这才是"已安装多大"）
    · 缺失         → 需要下载的**期望大小**（告诉用户要腾多少空间）
    · 待升级       → "-"（版本门槛，不按体积判定）
    · 都没有       → "-"
    以前只有权重项写了 expect，目录型条目一律 "-" —— 一列半空，看不出装了多少。
    """
    if status == "待升级":
        return "-"
    if status != "缺失" and actual:
        return rt.human_size(actual)
    if expect:
        return rt.human_size(expect)
    if actual:
        return rt.human_size(actual)
    return "-"


def _clip_text(txt, limit=52):
    """超长一行截断加省略号。

    缺失明细里的权重文件名是**一整个没有空格的长 token**，Tk 的 wraplength 只在
    空格处折行，超长单词依旧会被列宽切掉 —— 与其硬塞，不如截断（完整内容进日志）。
    """
    return txt if len(txt) <= limit else txt[:limit - 1] + "…"


class 部署卡:
    # pylint: disable=no-member  # mixin 约定：宿主 App 提供界面成员
    # ---- 缺失与部署卡（左栏设置区下方；v1.2.25 依用户反馈重做版式）----
    def _build_deploy_card(self, parent):
        """环境卡（v1.9.0 单页）：只显示摘要与入口，明细进弹窗。"""
        card = RoundedFrame(parent, outer=BG, pad=(6, 6))
        card.grid(row=0, column=1, sticky="nsew", padx=(S(7), 0))
        b = card.body

        head = tk.Frame(b, bg=CARD)
        head.pack(fill="x")
        swatch_text(head, 28, AMBER, "●", outer=CARD, radius=S(8), font=f(11)).pack(side="left")
        tk.Label(head, text="环境", bg=CARD, fg=TXT, font=f(10, True)).pack(
            side="left", padx=(S(9), 0))
        self._deploy_sum = tk.Label(head, text="探测中…", bg=CARD, fg=TXT2, font=f(8))
        self._deploy_sum.pack(side="right")

        self._deploy_todo = tk.Label(
            b, text="正在检查 %d 项部署清单…" % len(dl.DEPLOY_ITEMS), bg=CARD, fg=TXT2,
            font=f(8), anchor="w", justify="left", wraplength=S(380))
        self._deploy_todo.pack(fill="x", pady=(S(8), S(9)))

        row = tk.Frame(b, bg=CARD)
        row.pack(fill="x")
        RButton(row, text="查看并处理", command=self._open_deploy_window,
                fill=CARD2, fg=TXT, outer=CARD, font=f(9), pady=6,
                stretch=True).pack(side="left", fill="x", expand=True)
        RButton(row, text="刷新", command=lambda: self._refresh_deploy(verbose=True),
                fill="transparent", fg=TXT, border=BORDER, outer=CARD, font=f(9), pady=6,
                minwidth=64).pack(side="left", padx=(S(8), 0))

        tk.Label(b, text="缺失项会逐条列出；支持脚本安装 / 下载", bg=CARD, fg=TXT2,
                 font=f(8), anchor="w").pack(fill="x", pady=(S(8), 0))
        self._deploy_win = None          # 弹窗（打开过才有）
        self._refresh_deploy()

    # --- 状态 → 动作（就绪 = 已安装，不给按钮）---
    def _deploy_action(self, parent, item, status):
        if status == "就绪":
            return tk.Label(parent, text="已安装", bg=CARD, fg="#7FB77E", font=f(7))
        if item and item.get("script"):
            label = "升级" if status == "待升级" else "安装"
            return RButton(parent, text=label,
                           command=lambda: self.deploy.install(item["key"], item["script"]),
                           fill=CARD2, fg=TXT, outer=CARD, font=f(8), pady=1, minwidth=46)
        if item and item.get("restore"):
            return RButton(parent, text="恢复",
                           command=lambda: self.deploy.restore(item["key"]),
                           fill=CARD2, fg=TXT, outer=CARD, font=f(8), pady=1, minwidth=46)
        if item and item.get("installer"):
            return RButton(parent, text="安装",
                           command=lambda: self.deploy.install_builtin(item["key"]),
                           fill=CARD2, fg=TXT, outer=CARD, font=f(8), pady=1, minwidth=46)
        if item and item.get("hf"):
            return RButton(parent, text="下载",
                           command=lambda: self.deploy.download(item["key"]),
                           fill=CARD2, fg=TXT, outer=CARD, font=f(8), pady=1, minwidth=46)
        return tk.Label(parent, text="需手动", bg=CARD, fg=TXT2, font=f(7))

    @staticmethod
    def _deploy_brief(status, expect, actual=0):
        """行内状态短句：缺失→「缺失 · 需 X」；不完整→「不完整 · 已有 X / 需 Y」。"""
        if status == "就绪":
            return ""
        if status == "待升级":
            return status
        if status == "不完整" and actual:
            tail = "已有 " + rt.human_size(actual)
            if expect:
                tail += " / 需 " + rt.human_size(expect)
            return status + " · " + tail
        txt = status
        if expect:
            txt += " · 需 " + rt.human_size(expect)
        return txt

    def _refresh_deploy(self, verbose=False):
        """重跑探测并重建侧栏摘要 + 条目；弹窗开着时同步刷新。

        verbose=True（点「刷新」/ 安装下载完成后）才把每项缺失明细打进日志，
        免得每次启动都刷十几行噪音。
        """
        rows = dw.deploy_inventory(CONFIG)
        ready = sum(1 for r in rows if r[2] == "就绪")
        bad = [r for r in rows if r[2] != "就绪"]
        self._deploy_sum.configure(text="就绪 %d / %d" % (ready, len(rows)))
        if bad:
            names = "、".join(r[1] for r in bad[:3])
            if len(bad) > 3:
                names += " 等 %d 项" % len(bad)
            self._deploy_todo.configure(text="待处理：" + names, fg="#E06C75")
        else:
            self._deploy_todo.configure(text="全部就绪，无需处理", fg="#7FB77E")
        self.log("[部署] 探测 %d 项：就绪 %d / 未就绪 %d" % (len(rows), ready, len(bad)), "dim")
        if verbose:
            for key, name, status, note, expect, actual, script in bad:
                if note:
                    self.log("[部署] %s（%s）：%s" % (name, status, note), "dim")
        self._render_deploy_window(rows)

    # --- 完整清单弹窗：按工作流分组的卡片（v1.2.26）---
    def _open_deploy_window(self):
        win = self._deploy_win
        if win is not None and win.winfo_exists():
            win.deiconify()
            win.lift()
            win.focus_set()
            return
        win = tk.Toplevel(self.root)
        win.title("部署清单")
        win.configure(bg=BG)
        w, h = S(820), S(730)
        win.geometry("%dx%d+%d+%d" % (w, h,
                                      self.root.winfo_rootx() + S(40),
                                      self.root.winfo_rooty() + S(30)))
        win.minsize(S(680), S(460))
        win.transient(self.root)
        self._deploy_win = win
        head = tk.Frame(win, bg=BG)
        head.pack(fill="x", padx=S(16), pady=(S(14), S(4)))
        tk.Label(head, text="部署清单", bg=BG, fg=TXT, font=f(12, True)).pack(side="left")
        RButton(head, text="刷新", command=lambda: self._refresh_deploy(verbose=True),
                fill=CARD2, fg=TXT, outer=BG, font=f(9), pady=3).pack(side="right")
        tk.Label(win, text="按用途分组：公共组件装一次就够；其余按需安装/下载。"
                           "就绪项显示「已安装」，缺失项给「安装」或「下载」，版本不符给「升级」。",
                 bg=BG, fg=TXT2, font=f(8), anchor="w").pack(fill="x", padx=S(16))

        scroll = ScrollFrame(win, bg=BG, scrollbar=True, wheel="host")
        scroll.pack(fill="both", expand=True, padx=S(14), pady=(S(8), S(12)))
        self._deploy_inner = scroll.body
        self._render_deploy_window()

    def _render_deploy_window(self, rows=None):
        inner = getattr(self, "_deploy_inner", None)
        win = getattr(self, "_deploy_win", None)
        if inner is None or win is None or not win.winfo_exists():
            return
        for w in list(inner.winfo_children()):
            w.destroy()
        self._deploy_row_cells = {}       # key → 行内「大小」列（下载/安装进度就地刷新）
        rows = rows if rows is not None else dw.deploy_inventory(CONFIG)
        got = {r[0]: r for r in rows}
        for gkey, gtitle, gdesc in dl.GROUPS:
            grows = [got[it["key"]] for it in dl.items_of(gkey) if it["key"] in got]
            if grows:
                self._deploy_group_card(inner, gtitle, gdesc, grows)

    def _deploy_group_card(self, parent, gtitle, gdesc, grows):
        """一张分组卡：标题 + 组内就绪比 + 说明 + 逐项行。"""
        ready = sum(1 for r in grows if r[2] == "就绪")
        total = len(grows)
        card = RoundedFrame(parent, outer=BG, pad=(10, 7), radius=S(10))
        card.pack(fill="x", pady=(0, S(6)))
        body = card.body
        head = tk.Frame(body, bg=CARD)
        head.pack(fill="x")
        if ready == total:
            chip, color = "全部就绪", "#7FB77E"
        elif all(r[2] == "待升级" for r in grows if r[2] != "就绪"):
            chip, color = "待升级 %d 项" % (total - ready), "#E5A04C"
        else:
            chip, color = "缺 %d 项" % (total - ready), "#E06C75"
        # 标题前的状态点：不展开卡片也能看出这一组有没有缺口
        dot = tk.Canvas(head, width=S(8), height=S(8), bg=CARD, highlightthickness=0)
        dot.create_oval(1, 1, S(7), S(7), fill=color, outline="")
        dot.pack(side="left", padx=(0, S(6)))
        tk.Label(head, text=gtitle, bg=CARD, fg=TXT, font=f(10, True)).pack(side="left")
        tk.Label(head, text="%s · %d/%d" % (chip, ready, total), bg=CARD, fg=color,
                 font=f(8)).pack(side="right")
        tk.Label(body, text=gdesc, bg=CARD, fg=TXT2, font=f(7), anchor="w",
                 justify="left").pack(fill="x", pady=(S(2), S(4)))

        grid = tk.Frame(body, bg=CARD)
        grid.pack(fill="x")
        for col, minsize in ((0, 0), (1, S(54)), (2, S(76)), (3, S(84))):
            grid.columnconfigure(col, weight=1 if col == 0 else 0, minsize=minsize)

        name_cells = []
        for idx, (key, name, status, note, expect, actual, script) in enumerate(grows):
            item = dl.by_key(key)
            color = {"就绪": "#7FB77E", "缺失": "#E06C75", "不完整": "#E5A04C",
                     "待升级": "#E5A04C"}.get(status, TXT2)
            txt = _clip_text("%s（%s）" % (name, note), 46) if note else name
            name_cell = tk.Label(grid, text=txt, bg=CARD, fg=TXT, font=f(9), anchor="w",
                                 justify="left")
            name_cell.grid(row=idx, column=0, sticky="ew", padx=(S(6), S(4)), pady=S(2))
            st_cell = tk.Label(grid, text=status, bg=CARD, fg=color, font=f(8), anchor="w")
            st_cell.grid(row=idx, column=1, sticky="ew", padx=S(4), pady=S(2))
            sz_cell = tk.Label(grid, text=_size_text(status, expect, actual),
                               bg=CARD, fg=TXT2, font=f(8), anchor="e")
            sz_cell.grid(row=idx, column=2, sticky="ew", padx=S(4), pady=S(2))
            act = self._deploy_action(grid, item, status)
            act.grid(row=idx, column=3, sticky="e", padx=(S(4), S(6)), pady=S(2))
            self._deploy_row_cells[key] = sz_cell
            name_cells.append(name_cell)

        # 名称列跟着卡片宽折行（窗口可缩放）；超长无空格 token 仍由 _clip_text 兜住
        def _fit(_event=None):
            avail = max(S(180), grid.winfo_width() - S(54 + 76 + 84 + 40))
            for lbl in name_cells:
                try:
                    lbl.configure(wraplength=avail)
                except tk.TclError:
                    pass
        grid.bind("<Configure>", _fit)
        _fit()

    def _set_deploy_row(self, key, text):
        """主线程：把进度写到弹窗里对应条目的「大小」列（弹窗没开/已重建就忽略）。"""
        cell = getattr(self, "_deploy_row_cells", {}).get(key)
        if cell is None:
            return
        try:
            if cell.winfo_exists():
                cell.configure(text=text, fg=BLUE)
        except tk.TclError:
            pass
