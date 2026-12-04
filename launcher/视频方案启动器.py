# -*- coding: utf-8 -*-
"""ComfyUI 启动器 —— ComfyUI 底座 + FlashVSR / SeedVR2 / MiniMax H3 一键启动。

界面：深色 Fluent 三栏控制台（左＝导航 + 设置 / 中＝引擎参数 / 右＝服务 + 工作流），
      运行日志横跨中、右两列、压在两栏下方，
      纯 tkinter 自绘（圆角卡片 + 阴影 + 圆角按钮），零第三方依赖。
      设计蓝本见仓库分支 ui-redesign 的 redesign/video_launcher_sidebar.html。

设计要点（对应本机已踩过的坑）：
  * 所有 .ps1 一律 `powershell -NoProfile -ExecutionPolicy Bypass`（本机执行策略 Restricted）
  * 不用 -File 而用 -Command 包一层，先设 [Console]::OutputEncoding=UTF8 ——
    否则 PS 5.1 按 cp936 重编 python 的 UTF-8 输出，日志全变乱码
  * 子进程异步 + 日志实时回传（SeedVR2 一跑 20+ 分钟，绝不能卡 UI）
  * ffmpeg 目录显式前置 PATH，不依赖注册表
  * 探测 ComfyUI 必须绕开系统代理（Clash 会把 127.0.0.1 也代理掉，返回 502）
  * 跨线程不得直接操作 Tk 控件：后台线程只把结果投递回主线程（uiqueue / root.after）再刷新
"""
import json
import os
import queue
import sys
import subprocess

import tkinter as tk
from tkinter import filedialog
from tkinter import filedialog, messagebox, simpledialog

import ui_kit
from ui import branding, engine_forms
import 运行时 as rt
import 部署清单 as dl
import 部署下载 as dw
from controllers.jobs import JobRunner
from controllers.service import ServiceController
from controllers.deploy import DeployController
from controllers.tasks import TaskController
from controllers.workflow import WorkflowController
from ui_kit import (
    S, f,
    BG, CARD, CARD2, BORDER, TXT, TXT2,
    BLUE, PURP, TEAL, GREEN, AMBER, DARKTX, MUTED,
    RoundedFrame, RButton, swatch_text, NavItem, Dropdown,
    ProgressBar, ScrollFrame, LogView,
)

# ---------------------------------------------------------------- 配置
APP_DIR = os.path.dirname(os.path.abspath(sys.argv[0]))

APP_VER = "v1.7.14"                                 # 窗口标题与文档基线共用；发版必更
CONFIG = {
    "comfy_dir":    r"C:\AI\ComfyUI",
    "comfy_py":     r"C:\AI\ComfyUI\.venv\Scripts\python.exe",
    "deploy_root":  r"C:\AI\video-upscale-deploy",
    "ffmpeg_dir":   r"C:\AI\ffmpeg\bin",
    "input_dir":    r"E:\VideoUpscale\input",
    "output_dir":   r"E:\VideoUpscale\output",
    "comfy_url":    "http://127.0.0.1:8188",
    "log_dir":      os.path.join(APP_DIR, "logs"),   # 日志落盘目录（开关见 log_to_file）
    "log_to_file":  True,                            # 默认落盘（v1.6.2 起）；启动器配置.json 可改 false
}

def _autodetect_deploy_root():
    """部署包根目录自动定位（v1.2.19）：启动器现在住在 <deploy_root>/launcher/ 里，
    上一级就是部署包根，于是新用户 clone 完零配置即可用。

    判据与 运行时.STARTUP_PROBES 里 deploy_root 那一项保持一致（要有引擎子目录），
    否则就是"目录在、脚本没铺"的半成品，那还不如不用自动结果。
    探测不到返回空串。
    """
    parent = os.path.dirname(APP_DIR)
    if not parent or parent == APP_DIR:          # 已经在根上，没有再上一层
        return ""
    for marker in ("02-FlashVSR", "03-SeedVR2"):
        if os.path.isdir(os.path.join(parent, marker)):
            return parent
    return ""

# 仅在**内置默认路径不成立**时（换盘、新机器、整包挪走）才启用自动定位。
# 顺序很关键：这里的结果仍然会被紧随其后的「启动器配置.json」覆盖 ——
# 用户手写的路径永远最大，自动值只是"没写时的兜底"。
if not os.path.isdir(CONFIG["deploy_root"]):
    _auto_root = _autodetect_deploy_root()
    if _auto_root:
        CONFIG["deploy_root"] = _auto_root

_cfg_path = os.path.join(APP_DIR, "启动器配置.json")
if os.path.exists(_cfg_path):                       # 允许用同名 JSON 覆盖默认路径
    try:
        with open(_cfg_path, encoding="utf-8") as _fh:
            CONFIG.update(json.load(_fh))
    except Exception as e:
        print("配置文件读取失败，用默认值：", e)

import 部署卡
部署卡.CONFIG = CONFIG      # 部署卡是 App 的基类，与主程序共用同一个配置字典

def engine_ps(engine):
    """引擎批量放大脚本的路径。

    做成函数而不是模块级常量：用户在设置里改了 deploy_root 之后要立刻生效，
    常量则会一直指向启动时的那份（改了等于没改，下次点运行还是老路径）。
    """
    return os.path.join(CONFIG["deploy_root"], engine, "批量放大.ps1")

strip_ansi = rt.strip_ansi        # 日志清洗：剥掉 ComfyUI 新版注入的 ANSI 颜色码

# ---------------------------------------------------------------- 内置工作流 / 引擎数据
ENG = {
    "flashvsr": {"color": BLUE, "label": "FlashVSR", "avatar": "F"},
    "seedvr2":  {"color": PURP, "label": "SeedVR2",  "avatar": "S"},
    "minimax":  {"color": TEAL, "label": "MiniMax H3", "avatar": "M"},
}

# 内置工作流清单是纯数据（展示字段 + 节点步骤），已下沉到 运行时/工作流.py；
# 这里只留一个名字，其它地方照旧写 WORKFLOWS，改动面最小。
WORKFLOWS = rt.WORKFLOWS


# 崩溃日志：GUI 程序没有 stderr，出异常时窗口一闪就没了、什么也看不到。
# 故把未捕获异常统一写到 exe 同目录的「崩溃日志.log」（落盘实现见 运行时/日志.py）。
_CRASH_LOG_PATH = os.path.join(APP_DIR, rt.CRASH_LOG_NAME)


def install_crash_log():
    """装上「主线程 / 后台线程」异常兜底。必须在建 Tk 之前调用。"""
    global _CRASH_LOG_PATH
    _CRASH_LOG_PATH = rt.install_crash_log(APP_DIR)
    return _CRASH_LOG_PATH


def watch_tk_errors(root):
    """把 Tk 回调里的异常也记下来（须在建好 root 之后调用）。"""
    rt.watch_tk_errors(root, _CRASH_LOG_PATH)


def _write_crash(kind, exc_type, exc, tb):
    """给主线程心跳兜底：单个后台回调坏掉时记一笔，别让它拖垮整个刷新。"""
    rt.write_crash(_CRASH_LOG_PATH, kind, exc_type, exc, tb)


class App(部署卡.部署卡):
    # 类级默认：切引擎时要先读 mm_prompt 再重建卡片（v1.2.21 的"切走再切回不丢提示词"），
    # 首次进入时它还没被赋值 —— 声明在类级既表达"这是个可缺省成员"，也消掉 pylint E0203。
    mm_prompt = None

    def __init__(self, root):
        self.root = root
        self._init_window()
        self._init_state()
        self._init_logfile()
        self._build_ui()
        self._bootstrap()

    def _init_window(self):
        root = self.root
        root.title("ComfyUI 启动器 " + APP_VER)
        root.configure(bg=BG)
        branding.apply_window_icon(root)      # 标题栏 / 任务栏图标（缺失时静默跳过）
        # 尺寸按"内容需求"倒推：上排要同时容下中栏引擎卡（~497）与右栏（服务卡 128 + 工作流卡
        # 含详情 ~500），下排运行日志再要 ~276 —— 取 960 高，日志才有十几行可看。
        # （v1.2.4 是 900 高且给上排 weight=1，日志文本区只剩 84px / 约 4 行。）
        # 但**绝不能让窗口高过屏幕可用区**：高分屏下 S() 会放大（125% 时 S(900)=1125），
        # 在 1080p 屏上窗口底部（运行日志）会被顶到屏幕外 —— 看着就是"上面一大片空白、
        # 日志只剩一点点"，而实际是窗口根本没放下。
        scr_w, scr_h = root.winfo_screenwidth(), root.winfo_screenheight()
        avail_w, avail_h = scr_w - S(60), scr_h - S(90)     # 给标题栏 + 任务栏留余量
        w, h = min(S(1260), avail_w), min(S(960), avail_h)
        root.geometry("%dx%d+%d+%d" % (w, h,
                                       max(0, (scr_w - w) // 2), max(0, (scr_h - h) // 2 - S(20))))
        root.minsize(min(S(1040), avail_w), min(S(940), avail_h))

    def _init_state(self):
        self.logq = queue.Queue()
        self.uiqueue = queue.Queue()    # 后台线程 → 主线程的回调队列（tkinter 非线程安全，禁止跨线程碰控件）
        self.jobs = JobRunner(self.uiqueue.put)   # 后台任务统一入口：同名任务未结束会拒绝重入
        self.tasks = TaskController(
            CONFIG,
            log=self.log,
            post=self.uiqueue.put,
            jobs=self.jobs,
            notify=self._notify,
            set_task_ui=self._set_task_ui,
        )
        self._closing = False
        self.service = ServiceController(
            CONFIG,
            log=self.log,
            notify=self._notify,
            post=self.uiqueue.put,
            jobs=self.jobs,
            closing=lambda: self._closing,
            set_primary=self._set_primary_enabled,
        )
        self.deploy = DeployController(
            CONFIG,
            log=self.log,
            post=self.uiqueue.put,
            jobs=self.jobs,
            set_row=self._set_deploy_row,
            refresh=lambda: self._refresh_deploy(verbose=True),
            on_restored=self._after_deploy_restore,
            closing=lambda: self._closing,
        )
        self.workflow = WorkflowController(
            CONFIG, WORKFLOWS,
            config_path=_cfg_path,
            log=self.log,
            jobs=self.jobs,
            comfy_alive=self.service.comfy_alive,
        )
        self._run_btn = None            # 当前引擎卡上的「运行」按钮
        self._top_need = 0              # 上排内容实测高度（_sync_top_height 写回 rowconfigure）
        self._ui_ready = False          # UI 搭完前不触发上排高度自适配
        self._sync_pending = False      # after_idle 合并标记
        self._syncing = False           # 上排高度实测中（防 update_idletasks 重入）

    def _notify(self, kind, title, msg):
        """控制器只说要弹什么，弹窗方式留在 UI 层。"""
        if kind == "warning":
            messagebox.showwarning(title, msg)
        else:
            messagebox.showerror(title, msg)

    def _set_primary_enabled(self, enabled):
        btn = getattr(self, "btn_primary", None)
        if btn is not None:
            btn.set_state("normal" if enabled else "disabled")

    def _after_deploy_restore(self):
        """部署仓库资源铺完后：刷新清单，并刷新工作流下拉。"""
        self._refresh_deploy(verbose=True)
        self._rescan_wf_dir()

    def _init_logfile(self):
        # 日志落盘旁路（v1.2.8）：默认关闭；关着时是 NoopLog，日志漏斗处就不必判空
        rt.prune_logs(CONFIG["log_dir"])               # 先清 7 天前的旧日志，再开新文件
        self.logfile = rt.LogFile(CONFIG["log_dir"]) if CONFIG.get("log_to_file") else rt.NoopLog()
        if self.logfile.degraded:
            self.log("[日志] 落盘失败，已降级为不落盘：%s" % self.logfile.degraded, "warn")

    def _bootstrap(self):
        # 启动时只选中默认引擎、不滚动：让中栏停在引擎卡首屏
        self._select_nav("flashvsr", scroll=False)
        self._scan_wf_dir()             # v1.2.14：把 ComfyUI 里存的工作流并入下拉
        # v1.2.17：装桥接扩展（幂等）——「加载到画布」一键直达；顺带清掉 v1.2.16
        # 误同步的 API 格式文件（画布打不开）。扩展刚装/更新时需重启 ComfyUI 一次。
        act, msg = rt.install_bridge(CONFIG)
        self.log("[工作流] %s" % msg, "ok" if act != "fail" else "warn")
        cleaned, cmsg = rt.cleanup_synced_api(CONFIG)
        if cleaned:
            self.log("[工作流] %s" % cmsg, "dim")
        self._drain_log()
        self._probe_loop()

    # ================================================================ UI 搭建
    def _build_ui(self):
        app = tk.Frame(self.root, bg=BG)
        app.pack(fill="both", expand=True, padx=S(14), pady=S(14))
        self.app = app
        app.columnconfigure(1, weight=1)               # 中栏弹性
        # 上排**不给 weight**：它只该占到"内容实际需求"那么高（minsize 由 _sync_top_height 实测写回）。
        # v1.2.4 给上排 weight=1，结果剩余高度被它全吃掉：实测上排中栏空 137px、右栏空 258px，
        # 而下排运行日志文本区只剩 84px（约 4 行）。下排改为 weight=1，吃掉上排用不完的高度。
        app.rowconfigure(0, minsize=S(520))
        app.rowconfigure(1, weight=1, minsize=S(200))

        self._build_sidebar(app)      # 左栏（跨两行，保持通高）
        self._build_center(app)       # 中栏：引擎参数
        self._build_right(app)        # 右栏：服务卡 + 工作流卡
        self._build_logpane(app)      # 下排：运行日志（columnspan=2）

        self._ui_ready = True
        self._sync_top_height()

    # ---- 上排高度自适配（内容实测）----
    def _sync_top_height(self):
        """上排高度 = max(右栏工作流卡需求 + 冗余, 中栏服务卡+引擎卡需求)（v1.2.12）。

        v1.2.12 前需求 = max(中栏舞台, 右栏"服务卡+工作流卡")：两卡叠高把整排撑大、
        中栏下方空一片，下拉就地展开还会再跳。现在右栏只剩工作流卡、详情盒固定高
        （WF_DETAIL_H，两个分支同高）→ 右栏需求不随选择变化，**右栏公式定基准**；
        中栏只做兜底（FlashVSR 引擎卡比右栏定出的还高 ~77px，不兜底会藏住「运行放大」）。
        中栏舞台 weight=1 吃剩余，内容超出就滚动，不再让下拉/选择牵着整排跳。

        **实测前必须先 update_idletasks()**：Tk 的几何计算是 idle 任务，刚 pack 完
        新内容时 winfo_reqheight() 还是旧值（实测：选中工作流后立刻读是 263，
        跑一次 idle 才是 500）—— 用旧值就会把卡片截断，而且没有任何后续事件会纠正它。
        **不能在 <Configure> 里无条件调用**，否则"改 minsize → 触发 Configure → 再改"
        会死循环；_syncing 再挡一层重入。
        """
        if not getattr(self, "_ui_ready", False) or self._syncing:
            return
        self._syncing = True
        try:
            self.root.update_idletasks()
            # 右栏需求：取"最低那个子控件的底边"。用真实布局位置 + 自身需求高来算，
            # 对 pack/grid 的 pady / 卡片圆角内边距都免疫 —— 手工累加间距实测漏算过 14px。
            col_top = self.right_col.winfo_rooty()
            right = 0
            for child in self.right_col.winfo_children():
                right = max(right, child.winfo_rooty() - col_top + child.winfo_reqheight())
            # 中栏兜底：服务卡（恒定）+ 引擎卡需求。默认 FlashVSR 卡比右栏定出的高度
            # 还高 ~77px，纯右栏定高会把「运行放大」压到折叠线以下（v1.2.5 修过的 bug），
            # 故取两者较大 —— 只有中栏真装不下时才由中栏抬高整排。
            mid = (self.svc_card.winfo_reqheight() + S(14)
                   + self.stage.winfo_reqheight())
            need = max(right + S(32), mid, S(360))
            if abs(need - self._top_need) > S(2):
                self._top_need = need
                self.app.rowconfigure(0, minsize=need)
        finally:
            self._syncing = False

    def _schedule_top_sync(self):
        """合并多次请求：等这一轮布局稳定后（after_idle）再实测一次。"""
        if not getattr(self, "_ui_ready", False) or self._sync_pending:
            return
        self._sync_pending = True

        def run():
            self._sync_pending = False
            self._sync_top_height()

        self.root.after_idle(run)


    # ---- 左：导航 ----
    def _build_sidebar(self, parent):
        side = RoundedFrame(parent, outer=BG, pad=(4, 8), radius=S(12))
        side.grid(row=0, column=0, rowspan=2, sticky="nsew", padx=(0, S(14)))
        side.configure(width=S(206))
        side.pack_propagate(False)
        b = side.body
        self.sidebar = b                     # 左栏 body（设置常驻在此，渲染验证要断言它的落点）

        brand = tk.Frame(b, bg=CARD)
        brand.pack(fill="x", pady=(0, S(14)), padx=S(2))
        swatch_text(brand, 38, BLUE, "V", outer=CARD, radius=S(10), font=f(13, True)).pack(side="left")
        tk.Label(brand, text="ComfyUI 启动器", bg=CARD, fg=TXT, font=f(11, True)).pack(
            side="left", padx=(S(10), 0))

        # 导航只放「会切换中栏内容」的入口：三个引擎。
        # 服务卡（中栏顶部）、工作流卡（右栏）、设置（左栏下方）都是常显区，不做导航项
        self.nav_items = {}
        defs = [
            ("flashvsr", "FlashVSR", BLUE),
            ("seedvr2", "SeedVR2", PURP),
            ("minimax", "MiniMax H3", TEAL),
        ]
        for key, text, color in defs:
            it = NavItem(b, text, command=lambda k=key: self._select_nav(k),
                         color=color, outer=CARD)
            it.pack(fill="x", pady=1)
            self.nav_items[key] = it

        tk.Frame(b, height=1, bg=BORDER).pack(fill="x", pady=S(12), padx=S(6))
        self._build_settings_section(b)      # 设置常驻左栏下方，不再点导航到中栏刷出
        self._build_deploy_card(b)        # 缺失与部署卡（P0：探测 + 一键安装）

    # ---- 中：滚动舞台（引擎区）----
    def _build_center(self, parent):
        center = tk.Frame(parent, bg=BG)
        center.grid(row=0, column=1, sticky="nsew")
        center.rowconfigure(1, weight=1)      # 行 1 = 引擎舞台吃剩余（服务卡高度固定）
        center.columnconfigure(0, weight=1)

        # 行 0：服务卡回到中栏顶部（v1.2.12），右栏只剩工作流卡 → 整排不再被两卡叠高撑大
        self._build_service_card(center)

        # 行 1：滚动舞台（引擎卡；内容超出就滚动，不再撑大整排）
        self.stage_frame = ScrollFrame(center, bg=BG, wheel="global")
        self.stage_frame.grid(row=1, column=0, sticky="nsew")
        self.stage_cv = self.stage_frame.canvas      # 兼容旧引用（滚动定位）
        self.stage = self.stage_frame.body

        self._build_engine_area(self.stage)

    # ---- 工作流卡（右栏唯一卡片，常显不滚动）----
    def _build_workflow_card(self, parent):
        card = RoundedFrame(parent, outer=BG, pad=(6, 6))
        # 它是右栏最后一个控件：底部不留间距，行与行之间的留白由日志行的 pady 提供
        # （留了会让右栏需求多算 14px，把卡片自己挤矮）
        card.pack(fill="x")
        self.wf_card = card
        b = card.body

        # 窄栏（右栏 ~360px）排布：标题行 / 下拉独占一行 / 节点数小字一行
        head = tk.Frame(b, bg=CARD)
        head.pack(fill="x", pady=(0, S(10)))
        swatch_text(head, 30, TEAL, "⚙", outer=CARD, radius=S(8), font=f(13)).pack(side="left")
        tk.Label(head, text="选择 / 加载工作流", bg=CARD, fg=TXT, font=f(10, True)).pack(
            side="left", padx=(S(10), 0))
        self.btn_load = RButton(head, text="加载 .json", command=self._load_wf_json,
                                fill=TEAL, fg=DARKTX, border=None, outer=CARD, font=f(9), pady=6)
        self.btn_load.pack(side="right")
        self.btn_rescan = RButton(head, text="刷新", command=self._rescan_wf_dir,
                                  fill="transparent", fg=TXT, border=BORDER, outer=CARD,
                                  font=f(9), pady=6)
        self.btn_rescan.pack(side="right", padx=(0, S(6)))

        tk.Label(b, text="工作流", bg=CARD, fg=TXT2, font=f(9), anchor="w").pack(fill="x")
        self.wf_dd = Dropdown(b, self._wf_names(), command=self._on_wf_select,
                              outer=CARD, placeholder="— 请选择一套内置工作流 —", font=f(10))
        self.wf_dd.pack(fill="x", pady=(S(5), 0))
        self.wf_nodes = tk.Label(b, text="未选择 · 内置 %d 套" % len(WORKFLOWS),
                                 bg=CARD, fg=TXT2, font=f(8), anchor="w")
        self.wf_nodes.pack(fill="x", pady=(S(6), 0))

        self.wf_detail = ui_kit.WorkflowDetail(b, engines=ENG, outer=CARD,
                                               on_change=self._schedule_top_sync,
                                               on_push=self._push_wf,
                                               on_load=self._load_canvas,
                                               on_alias=self._wf_alias_edit)

    # ---- 工作流的选 / 载 / 推 ----
    def _wf_names(self, engine=None):
        return self.workflow.names(engine or getattr(self, "engine_key", None))

    def wf_picker(self, parent):
        """引擎卡里的工作流下拉：和右栏共用一份清单，双向同步（v1.7.1）。"""
        dd = Dropdown(parent, self._wf_names(), command=self._on_card_wf_select,
                      outer=CARD, placeholder="— 未选择（走批量参数）—",
                      font=f(10), height=S(34))
        if self.wf_dd.value:
            dd.set(self.wf_dd.value, notify=False)
        return dd

    def _on_card_wf_select(self, display):
        """卡片里选了：先同步右栏，再复用右栏的选中逻辑。"""
        self.wf_dd.set(display, notify=False)
        self._on_wf_select(display)

    def _workflow_selected(self):
        """当前是否有可选中的工作流（内置方案或目录/手动加载的图）。"""
        return self.workflow.active_wf() is not None or bool(self.workflow.cur_src)

    def _on_wf_select(self, display):
        """下拉里选了某一项（传进来的是**显示名**）：内置方案 → 已加载图 → 目录扫描。"""
        kind, wf, name, data, info = self.workflow.select(display)
        card_wf = getattr(self, "card_wf", None)
        if card_wf is not None and card_wf.value != display:
            card_wf.set(display, notify=False)
        if kind == "error":
            self.log("[工作流] %s" % info, "err")
            return
        if kind == "none":
            return
        if kind == "builtin":
            self.wf_nodes.configure(text="%d 节点" % info)
            self.wf_detail.show(wf, None, nodes=info)
            tag = "lw" if wf["engine"] == "minimax" else "ok"
            self.log("[工作流] 已选择 %s" % wf["name"], tag)
            # 同步左导航高亮与引擎标签（工作流自带引擎），不滚动以免把刚展开的详情甩出视野
            self._select_nav(wf["engine"], scroll=False)
            return
        self.wf_nodes.configure(text="%d 节点" % info)
        self.wf_detail.show(None, name, nodes=info, alias=self.workflow.alias_of(name))
        self.log("[工作流] 已选择 %s（%d 节点）" % (display, info), "lw")
        self.workflow.preheat(name, data)

    def _sync_wf_values(self):
        """右栏与引擎卡两份下拉共用一套选项；按当前引擎过滤，失效的选择一并清掉。"""
        names = self._wf_names()
        for dd in (self.wf_dd, getattr(self, "card_wf", None)):
            if dd is None:
                continue
            cur = dd.value
            dd.set_values(names)
            if cur and cur not in names:
                dd.set("", notify=False)
                self.workflow.clear_selection()

    def _load_wf_json(self):
        # 默认落在部署脚本目录的图库（图本来就在那儿），目录不在时交给系统默认位置
        start = CONFIG["deploy_root"] if os.path.isdir(CONFIG["deploy_root"]) else None
        p = filedialog.askopenfilename(title="选择 ComfyUI 工作流 .json", initialdir=start,
                                       filetypes=[("JSON", "*.json"), ("所有文件", "*.*")])
        if not p:
            return
        name, data, n, err = self.workflow.load_path(p)
        if err:
            self.log("[工作流] %s" % err, "err")
            return
        self._sync_wf_values()   # 先进下拉，再选中（顺序反了会被 set_values 清掉）
        self.wf_dd.set(self.workflow.alias_of(name))
        self.wf_nodes.configure(text="%d 节点" % n)
        self.wf_detail.show(None, name, nodes=n, alias=self.workflow.alias_of(name))
        self.log("[工作流] 已加载本地 %s（%d 节点）" % (name, n), "lw")
        self.workflow.preheat(name, data)

    def _scan_wf_dir(self, quiet=False):
        """扫 ComfyUI 的工作流目录，把里面的 .json 全部并入下拉（v1.2.14）。"""
        _, fresh, err = self.workflow.scan()
        if err:
            if not quiet:
                self.log("[工作流] %s" % err, "warn")
            return
        self._sync_wf_values()
        if not quiet and fresh:
            self.log("[工作流] 从 ComfyUI 工作流目录并入 %d 个工作流（下拉里直接可选）" % fresh,
                     "dim")
        self.wf_nodes.configure(text="未选择 · 内置 %d 套 · 已并入 %d 个"
                                % (len(WORKFLOWS), len(self.workflow.scanned)))

    def _rescan_wf_dir(self):
        """「刷新」：重扫目录 + 清节点定义缓存（ComfyUI 重启后插件可能变了）。"""
        self.workflow.clear_cache()
        self._scan_wf_dir()
        self.log("[工作流] 已重新扫描工作流目录", "dim")

    def _wf_alias_edit(self):
        """「备注」：给当前选中的本地工作流起个好记的名字（落盘到配置文件）。"""
        name = self.workflow.cur_src
        if not name:
            return
        new = simpledialog.askstring(
            "工作流备注名", "给「%s」起个好记的名字（留空清除备注）：" % name,
            initialvalue=self.workflow.alias.get(name, ""), parent=self.root)
        if new is None:
            return                                  # 取消：什么都不动
        new = new.strip()
        err = self.workflow.set_alias(name, new)
        if err:
            self.log("[工作流] 备注没存成：%s" % err, "err")
            return
        self._sync_wf_values()
        if self.workflow.loaded_api is not None:
            self.wf_dd.set(self.workflow.alias_of(name))
            self.wf_detail.show(None, name, nodes=rt.api_node_count(self.workflow.loaded_api),
                                alias=self.workflow.alias_of(name))
        self.log("[工作流] 备注已保存：%s → %s" % (name, new or "（已清除）"), "ok")

    def _wf_bad_media(self, key):
        """看这张图的素材路径是否失效。返回 (状态, 失效路径)：None=图还没转好。"""
        data, _err = self.workflow.data_for(key)
        if not data:
            return None, []
        api = self.workflow.api_cache.get(key) if rt.is_ui_graph(data) else data
        if api is None:
            return None, []
        field_of = dict(rt.API_INPUTS)
        bad = []
        for node in api.values():
            if not isinstance(node, dict):
                continue
            field = field_of.get(node.get("class_type"))
            p = (node.get("inputs") or {}).get(field) if field else None
            if isinstance(p, str) and p.strip() and not os.path.isfile(p.strip().strip('"')):
                bad.append(p.strip().strip('"'))
        return [], bad

    def _push_wf(self, to_queue, overrides=None, out_dir="", _tries=0):
        """把当前方案推给 ComfyUI（网络与文件读取全部在 WorkflowController 后台跑）。

        v1.2.11 起内置方案也能推：方案没带 API 图时，从部署脚本目录里读它绑定的那份图
        （见 运行时.pick_api），再把图里的素材换成界面上选的输入。
        v1.7.2 起支持「高级」改写：overrides 按键名覆盖参数，out_dir 换输出子目录。
        """
        # 先在主线程取完控件值，后台线程不再碰 Tk 变量
        wf = self.workflow.active_wf()
        name = wf["name"] if wf else (self.wf_dd.value or "未选择")
        video = self.in_var.get().strip() if getattr(self, "in_var", None) else ""
        prompt = self._mm_prompt_text()
        if not video and wf is None:
            # 图内路径失效时，等价于在 ComfyUI 里点一下素材部件重选文件：
            # 不选就不推，避免注定 400；选了就替换后再推。
            key = self.workflow.cur_src or ""
            state, bad = self._wf_bad_media(key) if key else ([], [])
            if state is None and key:
                if _tries < 40:                     # 预热转换是后台任务，等它一下
                    if _tries == 0:
                        self.log("[工作流] 正在准备图，稍候…", "dim")
                    self.root.after(250, lambda: self._push_wf(
                        to_queue, overrides, out_dir, _tries + 1))
                    return
                self.log("[工作流] 图还没准备好（未取到节点定义），稍后再试", "warn")
                return
            if bad:
                p = filedialog.askopenfilename(
                    parent=self.root,
                    title="图内素材不存在，选一个视频（等同在图里点素材按钮）",
                    filetypes=[("视频", "*.mp4 *.mov *.mkv *.avi *.webm"),
                               ("所有文件", "*.*")])
                if not p:
                    self.log("[工作流] 图内素材不存在，已取消推送：%s" % bad[0], "warn")
                    return
                video = p
                self.in_var.set(p)
                self.log("[工作流] 已替换素材：%s" % p, "dim")
        self.workflow.push(to_queue, wf, name, video, prompt, overrides, out_dir)

    def pick_out_dir(self, ent):
        """浏览选输出目录：转成相对 ComfyUI output 的前缀；不在它下面就只取目录名。"""
        base = os.path.join(CONFIG.get("comfy_dir", ""), "output")
        kw = {"parent": self.root}
        if os.path.isdir(base):
            kw["initialdir"] = base
        p = filedialog.askdirectory(**kw)
        if not p:
            return
        p = os.path.normpath(p)
        rel = os.path.relpath(p, base) if os.path.isdir(base) else ""
        if rel and not rel.startswith(".."):
            val = rel.replace("\\", "/")
        else:
            val = os.path.basename(p)
            self.log("[工作流] 该目录不在 ComfyUI output 下，只取目录名「%s」当前缀" % val,
                     "warn")
        ent.delete(0, "end")
        ent.insert(0, val)

    def _load_canvas(self):
        """「加载到画布」（v1.2.17）：经桥接扩展把所选工作流载入 ComfyUI 画布（不执行）。

        本地/扫描进来的图直接用（须是 UI 格式，画布只认这个）；内置方案按映射找
        画布版 UI 原件（见 运行时.WF_UI_SOURCES）。
        """
        wf = self.workflow.active_wf()
        name, data = None, None
        if wf is not None:
            name = self.workflow.alias_of(wf["name"])
        else:
            name = self.workflow.cur_src
            if name:
                data, err = self.workflow.data_for(name)
                if err:
                    self.log("[工作流] %s" % err, "err")
                    return
        if name is None or (wf is None and data is None):
            self.log("[工作流] 先在上方下拉里选一套工作流，再加载到画布", "warn")
            return
        if wf is None and not rt.is_ui_graph(data):
            self.log("[工作流] 「%s」是 API 格式，画布打不开（画布只认 UI 格式）；要执行请点「运行」"
                     % name, "warn")
            return
        ok, msg = self.workflow.load_canvas(name, wf, data)
        self.log("[工作流] %s" % msg, "ok" if ok else "warn")

    # ---- 引擎区（单卡，切换交给左导航）----
    def _build_engine_area(self, parent):
        # v1.2.3：去掉中栏那排 FlashVSR / SeedVR2 / MiniMax H3 切换按钮 ——
        # 左导航已经承担"切引擎"，两处入口重复且占掉首屏高度
        # v1.2.5：连「引擎 · 由左侧导航切换」这行小标题也去掉 —— 引擎卡自己有标题，
        # 这行只在白占 31px 高度，且"由左侧导航切换"是给开发者看的说明，不是用户需要的信息
        self.engine_card = RoundedFrame(parent, outer=BG, pad=(6, 6))
        self.engine_card.pack(fill="x", pady=(0, S(2)))

    def _render_engine(self, key):
        meta = ENG[key]
        self.engine_key = key
        card = self.engine_card
        card.set_fill(CARD)
        # v1.2.21：切引擎会重建整张卡，提示词是用户手写的，切走再切回不能丢
        if getattr(self, "mm_prompt", None) is not None:
            try:
                self._mm_prompt_cache = self.mm_prompt.get("1.0", "end").strip()
            except tk.TclError:
                pass
            self.mm_prompt = None
        for c in card.body.winfo_children():
            c.destroy()
        b = card.body

        engine_forms.build_header(b, meta, engine_forms.TITLES[key], engine_forms.TAGS[key])

        if key == "flashvsr":
            form = engine_forms.build_flashvsr(b, meta, self)
            self.card_wf = form["wf"]
            self.fv_scale, self.fv_out = form["scale"], form["out"]
            self._run_btn = form["run"]
        elif key == "seedvr2":
            form = engine_forms.build_seedvr2(b, meta, self)
            self.card_wf = form["wf"]
            self.sv_res, self.sv_out = form["res"], form["out"]
            self._run_btn = form["run"]
        else:
            self.card_wf = None
            form = engine_forms.build_minimax(
                b, meta, self,
                prompt_cache=getattr(self, "_mm_prompt_cache", ""),
                default_prompt=rt.MM_PROMPT_DEFAULT,
                on_open_web=self.service.open_web)
            self.mm_prompt = form["prompt"]
            self._run_btn = form["run"]
        self._sync_wf_values()         # 工作流清单跟着左导航切：只留当前引擎的
        self._schedule_top_sync()      # 引擎卡换了 → 上排高度需求跟着变

    def _mm_prompt_text(self):
        """当前提示词（卡片重建过就读缓存，保证切引擎不丢）。"""
        w = getattr(self, "mm_prompt", None)
        if w is not None:
            try:
                return w.get("1.0", "end").strip()
            except tk.TclError:
                return ""
        return getattr(self, "_mm_prompt_cache", "")

    def _reset_mm_prompt(self):
        w = getattr(self, "mm_prompt", None)
        if w is None:
            return
        w.delete("1.0", "end")
        w.insert("1.0", rt.MM_PROMPT_DEFAULT)

    def field_label(self, parent, text):
        tk.Label(parent, text=text, bg=parent["bg"], fg=TXT2, font=f(8), anchor="w").pack(
            fill="x", pady=(0, S(5)))

    def fields_input(self, parent):
        self.field_label(parent, "输入（视频 / 图片 / 整个文件夹）")
        row = tk.Frame(parent, bg=CARD)
        row.pack(fill="x", pady=(0, S(12)))
        self.in_var = tk.StringVar()
        ent = tk.Entry(row, textvariable=self.in_var, bg=CARD2, fg=TXT, font=f(9),
                       insertbackground=TXT, relief="flat", highlightthickness=1,
                       highlightbackground=BORDER, highlightcolor=BLUE)
        ent.pack(side="left", fill="x", expand=True, ipady=S(5))
        RButton(row, text="选文件", command=lambda: self._pick(self.in_var, True),
                fill=CARD2, fg=TXT, outer=CARD, font=f(9), pady=6).pack(side="left", padx=(S(8), 0))
        RButton(row, text="选文件夹", command=lambda: self._pick(self.in_var, False),
                fill=CARD2, fg=TXT, outer=CARD, font=f(9), pady=6).pack(side="left", padx=(S(8), 0))

    def run_button(self, parent, text, command, color):
        btn = RButton(parent, text=text, command=command, fill=color, fg=DARKTX,
                      border=None, outer=CARD, font=f(10, True), stretch=True, pady=9)
        btn.pack(fill="x", pady=(S(4), 0))
        return btn

    def goto_wf(self, parent):
        link = tk.Label(parent, text="工作流选择在右栏 ↑", bg=CARD, fg=TXT2, font=f(9),
                        cursor="hand2")
        link.pack(pady=(S(9), 0))
        link.bind("<Enter>", lambda e: link.configure(fg=TXT))
        link.bind("<Leave>", lambda e: link.configure(fg=TXT2))
        link.bind("<Button-1>", lambda e: self._flash_wf())

    def _flash_wf(self):
        """工作流卡固定在右栏、不在滚动舞台里，所以用一次描边闪烁提示它在哪。"""
        self.wf_card.set_border(BLUE)
        self.root.after(500, lambda: self.wf_card.set_border(BORDER))

    # ---- 左栏下方：设置（常驻，窄栏两行式）----
    def _build_settings_section(self, parent):
        """设置常驻左栏下方（v1.2.3）：不再做成「点导航 → 中栏单独刷出设置页」。

        左栏可用宽只有 ~174px，所以每项拆两行：标签行（右侧「打开」「修改」）+ 值行（自动换行）。
        v1.2.10 起还能改：点「修改」或直接点值行 → 弹输入框，保存后写回程序同目录的
        「启动器配置.json」、当场重测并刷新显示（不必重启程序）。渲染在 ui_kit.SettingsList，
        项数据（含实测结论）来自 运行时.config_items —— 与启动日志同一份判断。
        """
        tk.Label(parent, text="设置", bg=CARD, fg=TXT2, font=f(9), anchor="w").pack(
            fill="x", padx=S(2), pady=(0, S(2)))
        self.settings = ui_kit.SettingsList(parent, rt.config_items(CONFIG), outer=CARD,
                                            on_open=self._setting_open,
                                            on_save=self._setting_save)
        self.settings.pack(fill="x")
        row = tk.Frame(parent, bg=CARD)
        row.pack(fill="x", pady=(S(10), 0))
        RButton(row, text="打开输入", command=lambda: self._open_dir(CONFIG["input_dir"]),
                fill=CARD2, fg=TXT, outer=CARD, font=f(8), pady=5,
                stretch=True).pack(side="left", fill="x", expand=True)
        RButton(row, text="打开输出", command=lambda: self._open_dir(CONFIG["output_dir"]),
                fill=CARD2, fg=TXT, outer=CARD, font=f(8), pady=5,
                stretch=True).pack(side="left", fill="x", expand=True, padx=(S(6), 0))

    def _setting_open(self, key):
        """打开某一项：目录→资源管理器、文件→选中该文件、地址→浏览器（见 运行时.open_path）。"""
        if not rt.open_path(rt.field_kind(key), CONFIG.get(key, "")):
            messagebox.showwarning("打不开", CONFIG.get(key, "") or "（未配置）")

    def _setting_save(self, key, value):
        """写回配置文件并当场重测。返回错误串＝没存成（界面据此弹框并保持原显示）。"""
        err = rt.save_config(_cfg_path, {key: value})
        if err:
            return err
        CONFIG[key] = value
        if key == "comfy_url":                     # 服务卡上的地址跟着改，别显示成旧的
            self.svc_url.configure(text=value)
        self.log("[设置] %s = %s" % (rt.field_label(key), value), "hi")
        self.log(*rt.probe_line(CONFIG, key))      # 立刻复检：路径填错当场就能看见
        self.settings.set_items(rt.config_items(CONFIG))
        self._schedule_top_sync()
        return None

    # ---- 启动后台自检：下载代理 + torch/CUDA（v1.4.0）----
    def probe_env_async(self):
        """启动后异步跑环境自检，结果只写日志，不拖慢首屏。"""
        self.jobs.submit("env_probe", self._run_env_probe)

    def _run_env_probe(self):
        self.log("[自检] 下载代理 %s" % dw.proxy_hint(), "dim")
        ok, ver, cuda, msg = rt.probe_torch(CONFIG)
        if not ok:
            self.log("[自检] torch/CUDA：%s" % msg, "warn")
        elif cuda:
            self.log("[自检] torch %s · CUDA 可用" % ver, "ok")
        else:
            self.log("[自检] torch %s · CUDA 不可用（检查显卡驱动，或重装 ComfyUI 底座）" % ver, "warn")

    # ---- 服务卡（中栏顶部，常显）----
    def _build_service_card(self, parent):
        """ComfyUI 服务卡：v1.2.3 挪去右栏，v1.2.12 按用户要求回到中栏顶部。

        右栏"服务卡 + 工作流卡"叠起来会把整排高度撑大、中栏下方空一片；
        挪回宽的中栏后，四个按钮能排回一行且等大（统一 minwidth —— pack 的
        expand 只平分多余空间，基础分配按各自请求宽，"停止队列任务"6 个字
        比 4 字按钮天生宽两个字的量，不锁宽必然错位）。
        """
        card = RoundedFrame(parent, outer=BG, pad=(6, 6))
        card.grid(row=0, column=0, sticky="ew", pady=(0, S(14)))
        self.svc_card = card
        b = card.body

        head = tk.Frame(b, bg=CARD)
        head.pack(fill="x")
        self.svc_dot = tk.Canvas(head, width=S(9), height=S(9), bg=CARD,
                                 highlightthickness=0, bd=0)
        self._dot_id = self.svc_dot.create_oval(0, 0, S(9), S(9), fill=GREEN, outline="")
        self.svc_dot.pack(side="left", padx=(0, S(10)))
        tk.Label(head, text="ComfyUI 服务", bg=CARD, fg=TXT, font=f(10, True)).pack(side="left")
        self.svc_pill = tk.Label(head, text="未运行", bg=CARD2, fg=MUTED, font=f(9, True),
                                 padx=S(9), pady=S(2))
        self.svc_pill.pack(side="left", padx=(S(10), 0))
        # 实时状态（版本 / 显存）跟着服务卡走
        self.stat_lab = tk.Label(head, text="", bg=CARD, fg=MUTED, font=f(8))
        self.stat_lab.pack(side="right")

        self.svc_url = tk.Label(b, text=CONFIG["comfy_url"], bg=CARD, fg=TXT2, font=f(8),
                                anchor="w")
        self.svc_url.pack(fill="x", pady=(S(7), S(9)))

        # 四个按钮一行等大：内容不变 → 卡片高度恒定，不参与上排实测
        row = tk.Frame(b, bg=CARD)
        row.pack(fill="x")
        self.btn_primary = RButton(row, text="启动服务", command=self.service.primary_service,
                                   fill=CARD2, fg=TXT, outer=CARD, font=f(9), pady=6,
                                   minwidth=112, stretch=True)
        self.btn_primary.pack(side="left", fill="x", expand=True)
        RButton(row, text="打开网页", command=self.service.open_web, fill=CARD2, fg=TXT,
                outer=CARD, font=f(9), pady=6, minwidth=112, stretch=True).pack(
                    side="left", fill="x", expand=True, padx=(S(8), 0))
        self.btn_stop = RButton(row, text="停止服务", command=self.service.stop, fill=CARD2,
                                fg=TXT, outer=CARD, font=f(9), pady=6, state="disabled",
                                minwidth=112, stretch=True)
        self.btn_stop.pack(side="left", fill="x", expand=True, padx=(S(8), 0))
        self.btn_queue = RButton(row, text="停止队列任务", command=self.service.stop_queue,
                                 fill=CARD2, fg=TXT, outer=CARD, font=f(9), pady=6,
                                 state="disabled", minwidth=112, stretch=True)
        self.btn_queue.pack(side="left", fill="x", expand=True, padx=(S(8), 0))

    # ---- 右：工作流卡（右栏唯一卡片）----
    def _build_right(self, parent):
        col = tk.Frame(parent, bg=BG)
        col.grid(row=0, column=2, sticky="nsew", padx=(S(14), 0))
        col.configure(width=S(360))
        col.pack_propagate(False)
        self.right_col = col

        # 工作流卡（常显，不随中栏滚动）。上排高度就由它定（见 _sync_top_height）
        self._build_workflow_card(col)

    # ---- 底：运行日志（v1.2.4 起横跨中栏 + 右栏，两列同宽）----
    def _build_logpane(self, parent):
        holder = tk.Frame(parent, bg=BG)
        holder.grid(row=1, column=1, columnspan=2, sticky="nsew", pady=(S(14), 0))

        pane = RoundedFrame(holder, outer=BG, pad=(4, 4), radius=S(12))
        pane.pack(fill="both", expand=True)
        b = pane.body

        head = tk.Frame(b, bg=CARD)
        head.pack(fill="x", pady=(0, S(8)))
        tk.Label(head, text="运行日志", bg=CARD, fg=TXT, font=f(10, True)).pack(side="left")
        clr = tk.Label(head, text="清空", bg=CARD, fg=TXT2, font=f(9), cursor="hand2")
        clr.pack(side="right")
        clr.bind("<Enter>", lambda e: clr.configure(fg=TXT))
        clr.bind("<Leave>", lambda e: clr.configure(fg=TXT2))
        clr.bind("<Button-1>", lambda e: self.clear_log())
        tk.Frame(b, height=1, bg=BORDER).pack(fill="x")

        # height=4 只是"请求高度"下限（让下排高度稳定在 minsize 附近），实际随容器拉伸
        # LogView 内部沿用原 Text 的尺寸/配色，日志后处理（裁剪/落盘/着色）也收口在里面
        self.logtxt = LogView(
            b, logq=self.logq, sink=self.logfile, strip=strip_ansi,
            tag_for=rt.tag_for, on_line=self._maybe_progress,
        )
        self.logtxt.pack(fill="both", expand=True)

        tk.Frame(b, height=1, bg=BORDER).pack(fill="x")
        foot = tk.Frame(b, bg=CARD)
        foot.pack(fill="x", pady=(S(8), 0))
        self.pbar = ProgressBar(foot, outer=CARD)
        self.pbar.pack(fill="x")
        stat = tk.Frame(foot, bg=CARD)
        stat.pack(fill="x", pady=(S(6), 0))
        tk.Label(stat, text="任务进度", bg=CARD, fg=TXT2, font=f(8)).pack(side="left")
        self.pct_lab = tk.Label(stat, text="空闲", bg=CARD, fg=TXT2, font=f(8))
        self.pct_lab.pack(side="right")

    # ================================================================ 导航 / 滚动
    def _select_nav(self, key, scroll=True):
        """左导航点击：切引擎（重绘引擎卡），并把中间舞台滚到引擎卡。

        参数 scroll=False 用于程序启动时——只选中默认引擎、不滚动。

        注：引擎切换只有左导航这一个入口（v1.2.3 去掉了中栏重复的切换按钮）；
        服务卡（中栏顶部）、工作流卡（右栏）、设置（左栏下方）都是常显区，不做导航项。
        """
        for k, it in self.nav_items.items():
            it.set_active(k == key)
        if key in ("flashvsr", "seedvr2", "minimax"):
            self._render_engine(key)
            if scroll:
                self._scroll_to(self.engine_card)

    def _scroll_to(self, widget):
        self.stage.update_idletasks()
        total = max(1, self.stage.winfo_height())
        y = widget.winfo_y()
        self.stage_cv.yview_moveto(max(0.0, (y - S(12)) / total))

    # ================================================================ 小工具
    def _pick(self, var, is_file=True):
        if is_file:
            p = filedialog.askopenfilename(
                initialdir=CONFIG["input_dir"],
                filetypes=[("视频 / 图片", "*.mp4 *.avi *.mov *.mkv *.webm *.flv *.wmv "
                                          "*.png *.jpg *.jpeg *.webp *.bmp"),
                           ("视频", "*.mp4 *.avi *.mov *.mkv *.webm *.flv *.wmv"),
                           ("图片", "*.png *.jpg *.jpeg *.webp *.bmp"),
                           ("所有文件", "*.*")])
        else:
            p = filedialog.askdirectory(initialdir=CONFIG["input_dir"])
        if p:
            var.set(p)

    def _open_dir(self, d):
        if not rt.open_path("dir", d):
            messagebox.showwarning("目录不存在", d)

    # ================================================================ 日志
    def log(self, msg, tag=None):
        self.logq.put((msg.rstrip("\n"), tag))

    def clear_log(self):
        self.logtxt.clear()

    def _drain_log(self):
        """主线程心跳：排空日志队列 + 后台回调队列，然后重排程自己。

        外层必须 try/finally 保证重排程一定发生 —— 否则任何一个回调抛异常，
        `root.after` 就不再续上，日志与状态刷新会**永久停摆**（v1.1.2 的
        「日志刷新停摆」就是这一类静默故障，当时是靠运行期冒烟才抓到的）。
        """
        try:
            dirty = self.logtxt.drain()
            while True:
                try:
                    self.uiqueue.get_nowait()()
                except queue.Empty:
                    break
                except Exception:                  # 单个回调坏掉不该拖垮整个心跳
                    _write_crash("后台回调", *sys.exc_info())
            if dirty:
                self.logtxt.see_end()
        finally:
            if not self._closing:
                self.root.after(150, self._drain_log)

    def _maybe_progress(self, line):
        """解析日志行里的进度并更新进度条（解析规则见 运行时.progress_pct）。"""
        pct = rt.progress_pct(line)
        if pct is not None:
            self._set_pct(pct)

    def _set_pct(self, pct):
        pct = max(0, min(100, pct))       # 进度条自己会夹，但标签不会 —— 在源头夹住
        self.pbar.set(pct)
        self.pct_lab.configure(text="%d%%" % pct)

    def _set_task_ui(self, busy, name=""):
        if self._run_btn:
            self._run_btn.set_state("disabled" if busy else "normal")
        if busy:
            self.pct_lab.configure(text=name or "运行中")
        else:
            self.pbar.set(0)
            self.pct_lab.configure(text="空闲")

    def _get_input(self, name):
        p, err = rt.check_input(self.in_var.get(), name)
        if err:
            messagebox.showwarning("输入无效", err)
            return None
        return p

    def run_flashvsr(self):
        p = self._get_input("FlashVSR")
        if not p:
            return
        scale_txt = self.fv_scale.value or "跟随"
        if self._workflow_selected():
            # 选了工作流就按图跑；倍数选了具体值才改写图里的 scale
            ov = {} if scale_txt == "跟随" else {"scale": int(scale_txt.rstrip("x"))}
            self.log("[工作流] 按选中的工作流推送（未走批量脚本）", "dim")
            self._push_wf(False, ov, self.fv_out.get().strip())
            return
        scale = "2" if scale_txt == "跟随" else scale_txt.rstrip("x")
        args = ["-InputPath", p, "-Mode", "tiny", "-Scale", scale,
                "-Format", "video/h264-mp4", "-AutoStart"]
        self.tasks.run_ps("FlashVSR 放大（tiny / %sx）" % scale,
                          engine_ps("02-FlashVSR"), args)

    def run_seedvr2(self):
        p = self._get_input("SeedVR2")
        if not p:
            return
        res_txt = self.sv_res.value or "跟随"
        if self._workflow_selected():
            ov = {} if res_txt == "跟随" else {"resolution": int(res_txt)}
            self.log("[工作流] 按选中的工作流推送（未走批量脚本）", "dim")
            self._push_wf(False, ov, self.sv_out.get().strip())
            return
        res = "1080" if res_txt == "跟随" else res_txt
        args = ["-InputPath", p, "-Profile", "16g", "-Resolution", res]
        self.tasks.run_ps("SeedVR2 放大（16g 档 / 短边 %s）" % res,
                          engine_ps("03-SeedVR2"), args)

    # ================================================================ 后台探测
    def _probe_loop(self):
        if self._closing:
            return
        # JobRunner 同名防重入：上一轮没结束（http 3s + nvidia-smi 8s 可能超过 5s）就跳过，
        # 不会像旧实现那样越堆越多线程。
        self.jobs.submit(
            "probe",
            self.service.probe_once,
            on_done=self._apply_probe,
            on_error=lambda e, tb: self.log("[服务] 探测异常：%r" % e, "err"),
        )
        self.root.after(5000, self._probe_loop)

    def _apply_probe(self, st):
        alive, starting, own = st.alive, st.starting, st.own
        # 圆点
        color = GREEN if alive else (AMBER if starting else MUTED)
        self.svc_dot.itemconfigure(self._dot_id, fill=color)
        # 徽标
        if alive:
            self.svc_pill.configure(text="运行中", bg="#173a25", fg=GREEN)
        elif starting:
            self.svc_pill.configure(text="启动中…", bg="#3a3320", fg=AMBER)
        else:
            self.svc_pill.configure(text="未运行", bg=CARD2, fg=MUTED)
        self.stat_lab.configure(
            text=("v%s · %s" % (st.version, st.gpu)) if alive and st.gpu
            else (st.gpu if st.gpu else ""))
        # 主按钮
        if starting:
            self.btn_primary.set_text("启动中…")
            self.btn_primary.set_state("disabled")
        elif alive:
            self.btn_primary.set_text("重启服务")
            self.btn_primary.set_state("normal")
        else:
            self.btn_primary.set_text("启动服务")
            self.btn_primary.set_state("normal")
        # 停止：自己拉起的直接停；外部的走"按命令行找进程"也能停（v1.2.13）。
        # 服务活着但进程没匹配上时，点了会得到一句实话，而不是按钮灰着没法按。
        self.btn_stop.set_state("normal" if (own or alive) else "disabled")
        # 停止队列：只要服务活着就能清（外部启动的 ComfyUI 一样能中断/清队列，
        # 不像"停止服务"那样必须是自己拉起的进程）
        self.btn_queue.set_state("normal" if st.alive else "disabled")

    # ================================================================ 退出
    def on_close(self):
        self._closing = True
        if self.tasks.busy:
            if not messagebox.askyesno("任务还在跑",
                                       "任务「%s」还没结束，确定退出吗？\n（退出会中断任务）" % self.tasks.name):
                self._closing = False
                return
            self.tasks.terminate()
        if self.service.own:
            if messagebox.askyesno("关闭服务", "要一并关闭 ComfyUI 服务吗？"):
                self.service.terminate_own()
        dp = self.deploy.proc
        deploy_busy = (dp is not None and dp.poll() is None) or self.deploy.running
        if deploy_busy:
            if not messagebox.askyesno("部署还在跑",
                                       "安装/下载还没结束，退出会中断它。确定退出吗？"):
                self._closing = False
                return
            # 只 terminate PowerShell 不够：它还会拉起 python/pip 子进程。
            # 用 taskkill /T 连整棵进程树一起收掉。
            if dp is not None and dp.poll() is None:
                try:
                    subprocess.run(["taskkill", "/T", "/F", "/PID", str(dp.pid)],
                                   creationflags=rt.NO_WINDOW, timeout=10)
                except Exception:
                    pass
        self.logfile.close()          # 落盘旁路：退出前 flush，别把最后几行留在缓冲里
        self.root.destroy()


def main():
    install_crash_log()
    ui_kit.enable_dpi_awareness()
    root = tk.Tk()
    watch_tk_errors(root)
    ui_kit.init_scaling(root)

    app = App(root)
    root.protocol("WM_DELETE_WINDOW", app.on_close)
    app.log("ComfyUI 启动器已启动", "hi")
    for _msg, _tag in rt.startup_lines(CONFIG):
        app.log(_msg, _tag)
    app.probe_env_async()          # 代理探测 + torch/CUDA：后台跑，别拖慢首屏
    root.mainloop()


if __name__ == "__main__":
    main()
