# -*- coding: utf-8 -*-
"""ComfyUI 启动器 —— 只管把 ComfyUI 拉起来，工作流在 ComfyUI 里跑。

界面（v1.9.0 单页，深色原始 Tk 极简版）：
  顶栏：标题 + 状态 / 检查更新 / 刷新 / 设置
  服务卡：启动 / 重启、打开网页、停止
  工作流卡：目录、数量与格式结论、打开文件夹
  环境卡：部署检查摘要（含底座版本升级）、查看并处理
  输出目录条：当前输出目录 + 打开输出目录按钮
  底部：运行日志 + 进度

纯 tkinter 原生控件（直角面板 + tk.Button），零第三方依赖。
运行统一在 ComfyUI 左下角「工作流」里进行；本程序不推送、不提交 /prompt。
"""
import json
import os
import queue
import sys

import tkinter as tk
from tkinter import messagebox

import ui_kit
from ui import branding, dialogs
import 运行时 as rt
import 部署下载 as dw
import 部署卡
import 更新卡
from controllers.jobs import JobRunner
from controllers.service import ServiceController
from controllers.deploy import DeployController
from controllers.workflow import WorkflowController
from controllers.update import UpdateController
from ui_kit import (
    S, f,
    BG, CARD, CARD2, BORDER, TXT, TXT2,
    BLUE, DARKTX, GREEN, AMBER, MUTED,
    Panel, RButton, LinkButton, ProgressBar, LogView,
)

# ---------------------------------------------------------------- 配置
APP_DIR = os.path.dirname(os.path.abspath(sys.argv[0]))

APP_VER = "v1.17.0"                                 # 窗口标题与文档基线共用；发版必更
CONFIG = {
    "comfy_dir":    r"C:\AI\ComfyUI",
    "comfy_py":     r"C:\AI\ComfyUI\.venv\Scripts\python.exe",
    "deploy_root":  r"C:\AI\video-upscale-deploy",
    "workflow_library_dir": "",                       # 工作流实体库；留空 = <deploy_root>\workflow-library
    "ffmpeg_dir":   r"C:\AI\ffmpeg\bin",
    "input_dir":    r"E:\VideoUpscale\input",
    "output_dir":   r"E:\VideoUpscale\output",
    "comfy_url":    "http://127.0.0.1:8188",
    "vram_profile": "auto",                          # 12G / 16G / auto（按 nvidia-smi 自动识别）
    "log_dir":      os.path.join(APP_DIR, "logs"),   # 日志落盘目录（开关见 log_to_file）
    "log_to_file":  True,                            # 默认落盘（v1.6.2 起）；启动器配置.json 可改 false
}


def _autodetect_deploy_root():
    """部署包根目录自动定位（v1.2.19）：启动器住在 <deploy_root>/launcher/ 里，
    上一级就是部署包根，新用户 clone 完零配置即可用。
    """
    parent = os.path.dirname(APP_DIR)
    if not parent or parent == APP_DIR:
        return ""
    for marker in ("02-FlashVSR", "03-SeedVR2"):
        if os.path.isdir(os.path.join(parent, marker)):
            return parent
    return ""


# 仅在**内置默认路径不成立**时（换盘、新机器、整包挪走）才启用自动定位。
# 顺序：自动值只是兜底，随后用户手写的「启动器配置.json」永远最大。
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

strip_ansi = rt.strip_ansi        # 日志清洗：剥掉 ComfyUI 新版注入的 ANSI 颜色码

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


class App(更新卡.更新卡, 部署卡.部署卡):
    def __init__(self, root):
        self.root = root
        self._init_window()
        self._init_state()
        self._init_logfile()
        self._build_ui()
        self._bootstrap()

    # ================================================================ 初始化
    def _init_window(self):
        root = self.root
        root.title("ComfyUI 启动器 " + APP_VER)
        root.configure(bg=BG)
        branding.apply_window_icon(root)      # 标题栏 / 任务栏图标（缺失时静默跳过）

        # 单页启动器：900×700 足够放下服务卡 + 两张摘要卡 + 十几行日志。
        # 仍按屏幕可用区夹住：高分屏下 S() 会放大，不夹会把窗口顶到屏幕外。
        scr_w, scr_h = root.winfo_screenwidth(), root.winfo_screenheight()
        avail_w, avail_h = scr_w - S(60), scr_h - S(90)
        w, h = min(S(900), avail_w), min(S(700), avail_h)
        root.geometry("%dx%d+%d+%d" % (w, h,
                                       max(0, (scr_w - w) // 2), max(0, (scr_h - h) // 2 - S(20))))
        root.minsize(min(S(820), avail_w), min(S(620), avail_h))

    def _init_state(self):
        self.logq = queue.Queue()
        self.uiqueue = queue.Queue()    # 后台线程 → 主线程的回调队列（tkinter 非线程安全）
        self.jobs = JobRunner(self.uiqueue.put)   # 后台任务统一入口：同名任务未结束会拒绝重入
        self._closing = False
        self._remote_workflow_sync_started = False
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
            on_workflows_synced=self._after_remote_workflow_sync,
        )
        self.workflow = WorkflowController(CONFIG)
        self.update = UpdateController(
            CONFIG, log=self.log, post=self.uiqueue.put, jobs=self.jobs,
            closing=lambda: self._closing, app_version=APP_VER,
            on_event=self._on_update_event)
        self._init_update()
        self._settings_win = None
        self._init_vram_state()

    def _init_vram_state(self):
        """初始化显存档位（不启动 nvidia-smi，探测异步进行）。

        显式配置：立刻采用该档位；auto/缺省：先按默认 12G 出界面并同步，
        后台探测返回后再修正档位。
        """
        raw = CONFIG.get("vram_profile")
        self._vram_cfg_raw = raw
        self._gpu_total_gb = None
        self._vram_probe_done = False
        self._vram_user_override = False
        profile, source = rt.resolve_profile(raw, None, detect=False)
        CONFIG["vram_profile"] = profile
        self._vram_source = source
        self._vram_was_explicit = bool(rt.normalize_profile(raw))
        self._vram_hw = rt.normalize_profile(CONFIG.get("vram_profile_hw"))

    @staticmethod
    def _profile_summary(profile):
        return ("0.5MP + conv 视频 VAE" if rt.normalize_profile(profile) == "12g"
                else "0.9MP + bf16 视频 VAE")

    def _log_vram_profile(self):
        profile = rt.profile_of_cfg(CONFIG)
        label = rt.profile_label(profile)
        gbt = rt.gpu_text(self._gpu_total_gb)
        if self._vram_source == "auto":
            why = "自动识别本机 %s 显存" % gbt
        elif self._vram_source == "config":
            if not self._vram_probe_done:
                why = "配置指定（显存后台检测中）"
            else:
                why = "配置指定" + ("（本机 %s 显存）" % gbt if gbt
                                    else "（未检测到 NVIDIA 显存）")
        elif not self._vram_probe_done:
            why = "显存后台检测中，暂按默认档"
        else:
            why = "未检测到 NVIDIA 显卡，使用默认档"
        self.log("[显存] 当前档位 %s（%s）· LTX-2.5 预设：%s"
                 % (label, why, self._profile_summary(profile)), "hi")

    def _start_vram_probe(self):
        """后台探测本机总显存；结果经 uiqueue 回到主线程处理。"""
        if not self.jobs.submit("vram_probe", rt.detect_vram_gb,
                                on_done=self._on_vram_probe_done,
                                on_error=self._on_vram_probe_error):
            self._on_vram_probe_error(RuntimeError("探测任务未能启动"), "")

    def _on_vram_probe_error(self, exc, _tb):
        self._on_vram_probe_done(None, error=exc)

    def _on_vram_probe_done(self, gpu_gb, error=None):
        """主线程处理探测结果：更新档位；必要时提示跨机器配置差异。"""
        if self._closing:
            return
        self._vram_probe_done = True
        self._gpu_total_gb = gpu_gb
        if error is not None:
            self.log("[显存] 后台探测失败：%s；沿用当前档位 %s（%s）"
                     % (error, rt.profile_label(CONFIG.get("vram_profile")),
                        self._profile_summary(CONFIG.get("vram_profile"))), "warn")
            self._auto_sync_remote_workflows()
            return
        if self._vram_was_explicit:
            detected = rt.profile_for_vram(gpu_gb) if gpu_gb is not None else ""
            if self._vram_user_override:
                # 探测期间用户已手动点档：记住这台机器已确认，不再弹窗打扰
                self._remember_vram_hw(detected)
            else:
                self._maybe_ask_vram_switch()
            self._log_vram_profile()
            self._auto_sync_remote_workflows()
            return
        profile, source = rt.resolve_profile(self._vram_cfg_raw, gpu_gb, detect=False)
        self._vram_source = source
        old = rt.profile_of_cfg(CONFIG)
        CONFIG["vram_profile"] = profile
        self._refresh_profile_buttons()
        if old != profile:
            self.log("[显存] 检测到本机 %s 显存，自动切换为 %s 档"
                     % (rt.gpu_text(gpu_gb), rt.profile_label(profile)), "hi")
            self._sync_after_profile_switch(profile)
        self._log_vram_profile()
        self._auto_sync_remote_workflows()

    def _remember_vram_hw(self, detected):
        if not detected or self._vram_hw == detected:
            return
        self._vram_hw = detected
        err = rt.save_config(_cfg_path, {"vram_profile_hw": detected})
        if err:
            self.log("[显存] 硬件确认状态写入配置失败：%s" % err, "warn")

    def _maybe_ask_vram_switch(self):
        """配置里存的是另一台机器选的档位、与本机显存不一致时，启动后问一次。"""
        gb = self._gpu_total_gb
        if not self._vram_was_explicit or gb is None or self._vram_user_override:
            return
        current = rt.profile_of_cfg(CONFIG)
        detected = rt.profile_for_vram(gb)
        if rt.profile_matches_gpu(current, gb) or self._vram_hw == detected:
            return
        cur_lab, det_lab = rt.profile_label(current), rt.profile_label(detected)
        msg = ("检测到本机显存 %s，更适合 %s 档；当前配置是 %s 档。\n\n"
               "切换后会改用 %s 档的 LTX-2.5 工作流预设，并写回启动器配置.json。"
               % (rt.gpu_text(gb), det_lab, cur_lab, det_lab))
        pick = dialogs.ask_choice(
            self.root, "显存档位", msg,
            [("keep", "保持 %s 档" % cur_lab, False),
             (detected, "切换到 %s 档" % det_lab, True)])
        if pick == detected:
            self._set_vram_profile(detected, sync=True)
        elif pick == "keep":
            self._remember_vram_hw(detected)
            self.log("[显存] 已按配置保持 %s 档（本机检测为 %s 显存）"
                     % (cur_lab, rt.gpu_text(gb)), "dim")

    def _refresh_profile_buttons(self):
        active = rt.profile_of_cfg(CONFIG)
        for p, btn in getattr(self, "_profile_btns", {}).items():
            if p == active:
                btn.set_fill(BLUE, fg=DARKTX, border=BLUE)
            else:
                btn.set_fill(CARD2, fg=TXT2, border=BORDER)

    def _on_profile_clicked(self, profile):
        if rt.normalize_profile(profile) == rt.profile_of_cfg(CONFIG):
            return
        if self.deploy.busy():
            messagebox.showwarning("部署进行中", "安装/下载任务还没结束，完成后再切换显存档位。")
            return
        self._set_vram_profile(profile, sync=True)

    def _set_vram_profile(self, profile, *, sync):
        """切换显存档位：写回配置、刷新顶栏按钮，并按需同步对应工作流预设。"""
        profile = rt.normalize_profile(profile) or rt.DEFAULT_PROFILE
        old = rt.profile_of_cfg(CONFIG)
        if old != profile:
            self._vram_user_override = True
            self._vram_was_explicit = True
            self._vram_source = "config"
        CONFIG["vram_profile"] = profile
        self._refresh_profile_buttons()
        updates = {"vram_profile": profile}
        if self._gpu_total_gb is not None:
            self._vram_hw = rt.profile_for_vram(self._gpu_total_gb)
            updates["vram_profile_hw"] = self._vram_hw
        err = rt.save_config(_cfg_path, updates)
        if err:
            self.log("[显存] 档位写入配置失败（本次运行仍生效）：%s" % err, "warn")
        if old == profile:
            return
        label = rt.profile_label(profile)
        self.log("[显存] 已切换为 %s 档 · LTX-2.5 预设：%s"
                 % (label, self._profile_summary(profile)), "hi")
        if sync:
            self._sync_after_profile_switch(profile)

    def _sync_after_profile_switch(self, profile):
        label = rt.profile_label(profile)
        try:
            added, updated, msg = self.deploy.sync_workflows()
            parts = []
            if added:
                parts.append("新增 %d 份" % added)
            if updated:
                parts.append("更新 %d 份" % updated)
            if parts:
                self.log("[工作流] 已按 %s 档切换：%s（%s）"
                         % (label, "，".join(parts), msg), "ok")
        except Exception as exc:      # 同步失败不影响档位选择，只提示
            self.log("[工作流] 按 %s 档同步失败：%s" % (label, exc), "warn")
        self._refresh_workflows()
        self._refresh_deploy()
        if self.service.state.alive:
            self.log("[显存] 工作流文件已切换；在 ComfyUI 页面刷新工作流列表即可生效", "dim")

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
        """部署仓库资源铺完后：刷新环境清单与工作流摘要。"""
        self._refresh_deploy(verbose=True)
        self._refresh_workflows(verbose=True)

    def _after_remote_workflow_sync(self):
        """云端预设拉取完成后：刷新工作流摘要与环境清单。"""
        self._refresh_workflows()
        self._refresh_deploy()

    def _auto_sync_remote_workflows(self):
        """显存档位确定后，后台检查一次 GitHub 云端预设（只执行一次）。"""
        if self._closing or self._remote_workflow_sync_started:
            return
        self._remote_workflow_sync_started = True
        self.deploy.sync_workflows_remote(manual=False)

    def _init_logfile(self):
        # 日志落盘旁路（v1.2.8）：默认关闭；关着时是 NoopLog，日志漏斗处就不必判空
        rt.prune_logs(CONFIG["log_dir"])               # 先清 7 天前的旧日志，再开新文件
        self.logfile = rt.LogFile(CONFIG["log_dir"]) if CONFIG.get("log_to_file") else rt.NoopLog()
        if self.logfile.degraded:
            self.log("[日志] 落盘失败，已降级为不落盘：%s" % self.logfile.degraded, "warn")

    def _bootstrap(self):
        self._drain_log()
        self._start_vram_probe()
        self._probe_loop()
        self.root.after(8000, self._auto_check_update)
        self._log_vram_profile()
        self._autosync_bundled_workflows()

    def _auto_check_update(self):
        if not self._closing:
            self.update.check(manual=False)

    def _autosync_bundled_workflows(self):
        """启动时静默同步内置 UI 工作流（v1.10.2 根因修复）。

        只补新增模板 / 更新未被用户改过的内置模板；不覆盖用户文件、不复活用户删除项。
        同步完刷新工作流卡；出错只记一行警告，不阻塞启动。
        """
        try:
            added, updated, msg = self.deploy.sync_workflows()
            if added or updated:
                parts = []
                if added:
                    parts.append("新增 %d 份" % added)
                if updated:
                    parts.append("更新 %d 份" % updated)
                self.log("[工作流] 内置模板已自动同步：%s（%s）"
                         % ("，".join(parts), msg), "ok")
        except Exception as exc:
            self.log("[工作流] 内置模板自动同步失败（不影响使用）：%s" % exc, "warn")
        self._refresh_workflows()

    # ================================================================ UI 搭建
    def _build_ui(self):
        app = tk.Frame(self.root, bg=BG)
        app.pack(fill="both", expand=True, padx=S(16), pady=S(14))
        self.app = app
        app.columnconfigure(0, weight=1)
        app.rowconfigure(4, weight=1, minsize=S(180))   # 日志吃剩余高度

        self._build_topbar(app)        # row 0
        self._build_service_card(app)  # row 1
        row = tk.Frame(app, bg=BG)     # row 2：工作流 / 环境
        row.grid(row=2, column=0, sticky="nsew", pady=(S(12), 0))
        row.columnconfigure(0, weight=1)
        row.columnconfigure(1, weight=1)
        self._build_workflow_card(row)
        self._build_deploy_card(row)
        self._build_output_row(app)    # row 3：输出目录直达
        self._build_logpane(app)       # row 4

    def _build_topbar(self, parent):
        bar = tk.Frame(parent, bg=BG)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, S(10)))
        tk.Label(bar, text="ComfyUI 启动器", bg=BG, fg=TXT, font=f(10, True)).pack(side="left")
        right = tk.Frame(bar, bg=BG)
        right.pack(side="right")
        prof = tk.Frame(right, bg=BG)
        prof.pack(side="left", padx=(0, S(10)))
        tk.Label(prof, text="显存档", bg=BG, fg=MUTED, font=f(8)).pack(side="left", padx=(0, S(4)))
        self._profile_btns = {}
        for key in rt.PROFILES:
            btn = RButton(prof, text=rt.profile_label(key),
                          command=lambda k=key: self._on_profile_clicked(k),
                          fill=CARD2, fg=TXT2, outer=BG, font=f(8), pady=3, minwidth=38)
            btn.pack(side="left", padx=(0, S(4)))
            self._profile_btns[key] = btn
        self._refresh_profile_buttons()
        self.stat_lab = tk.Label(right, text="", bg=BG, fg=MUTED, font=f(8))
        self.stat_lab.pack(side="left", padx=(0, S(10)))
        self._build_update_link(right)
        RButton(right, text="刷新", command=self._refresh_all, fill=CARD2, fg=TXT,
                outer=BG, font=f(9), pady=4, minwidth=56).pack(side="left", padx=(0, S(6)))
        RButton(right, text="设置", command=self._open_settings_window, fill=CARD2, fg=TXT,
                outer=BG, font=f(9), pady=4, minwidth=56).pack(side="left")

    def _refresh_all(self):
        self._refresh_workflows(verbose=True)
        self._refresh_deploy(verbose=True)

    # ---- 服务卡 ----
    def _build_service_card(self, parent):
        """ComfyUI 服务卡：状态、地址、三个动作。"""
        card = Panel(parent, outer=BG, pad=(10, 8))
        card.grid(row=1, column=0, sticky="ew")
        self.svc_card = card
        b = card.body

        head = tk.Frame(b, bg=CARD)
        head.pack(fill="x")
        tk.Label(head, text="ComfyUI 服务", bg=CARD, fg=TXT, font=f(10, True)).pack(side="left")
        self.svc_pill = tk.Label(head, text="未运行", bg=CARD, fg=MUTED, font=f(9, True))
        self.svc_pill.pack(side="left", padx=(S(10), 0))

        self.svc_url = tk.Label(b, text=CONFIG["comfy_url"], bg=CARD, fg=TXT2, font=f(8),
                                anchor="w")
        self.svc_url.pack(fill="x", pady=(S(6), S(8)))

        row = tk.Frame(b, bg=CARD)
        row.pack(fill="x")
        self.btn_primary = RButton(row, text="启动服务", command=self.service.primary_service,
                                   fill=BLUE, fg=DARKTX, border=None, outer=CARD, font=f(9),
                                   pady=6, minwidth=150, stretch=True)
        self.btn_primary.pack(side="left", fill="x", expand=True)
        RButton(row, text="打开网页", command=self.service.open_web, fill=CARD2, fg=TXT,
                outer=CARD, font=f(9), pady=6, minwidth=150, stretch=True).pack(
                    side="left", fill="x", expand=True, padx=(S(6), 0))
        self.btn_stop = RButton(row, text="停止服务", command=self.service.stop, fill=CARD2,
                                fg=TXT, outer=CARD, font=f(9), pady=6, state="disabled",
                                minwidth=150, stretch=True)
        self.btn_stop.pack(side="left", fill="x", expand=True, padx=(S(6), 0))

    # ---- 工作流卡 ----
    def _build_workflow_card(self, parent):
        card = Panel(parent, outer=BG, pad=(10, 8))
        card.grid(row=0, column=0, sticky="nsew", padx=(0, S(6)))
        b = card.body

        head = tk.Frame(b, bg=CARD)
        head.pack(fill="x")
        tk.Label(head, text="工作流", bg=CARD, fg=TXT, font=f(10, True)).pack(side="left")
        self.wf_sum = tk.Label(head, text="扫描中…", bg=CARD, fg=TXT2, font=f(8))
        self.wf_sum.pack(side="right")

        self.wf_path = tk.Label(b, text=rt.workflow_display_dir(CONFIG), bg=CARD, fg=TXT2, font=f(8),
                                anchor="w", justify="left", wraplength=S(380))
        self.wf_path.pack(fill="x", pady=(S(6), S(8)))

        btns = tk.Frame(b, bg=CARD)
        btns.pack(fill="x")
        self.wf_btns = btns
        RButton(btns, text="打开工作流文件夹", command=self._open_wf_dir, fill=CARD2, fg=TXT,
                outer=CARD, font=f(9), pady=6, stretch=True, minwidth=150).pack(
            side="left", fill="x", expand=True)
        RButton(btns, text="同步预设", command=self._sync_remote_workflows, fill=CARD2,
                fg=TXT, outer=CARD, font=f(9), pady=6, stretch=True, minwidth=150).pack(
            side="left", fill="x", expand=True, padx=(S(6), 0))

    def _sync_remote_workflows(self):
        """手动从 GitHub 检查并拉取云端预设（后台执行，失败回退本地内置）。"""
        self.deploy.sync_workflows_remote(manual=True)

    def _refresh_workflows(self, verbose=False):
        """扫描 ComfyUI 工作流目录：显示数量与格式结论。"""
        names, err = self.workflow.scan()
        self.wf_path.configure(text=rt.workflow_display_dir(CONFIG))
        if err:
            self.wf_sum.configure(text="目录不存在", fg=AMBER)
            if verbose:
                self.log("[工作流] %s" % err, "warn")
            return
        bad = self.workflow.bad_names()
        total = len(names)
        if bad:
            self.wf_sum.configure(text="%d 份 · %d 份异常" % (total, len(bad)), fg=AMBER)
            self.log("[工作流] %d 份 JSON，%d 份画布打不开：%s"
                     % (total, len(bad), "、".join(bad[:4])), "warn")
        else:
            self.wf_sum.configure(text="%d 份 · 全部可打开" % total, fg=GREEN)
            if verbose:
                self.log("[工作流] %d 份 JSON，全部为可打开的 UI 格式" % total, "ok")

    def _open_wf_dir(self):
        """打开工作流实体目录（程序自己的 workflow-library）：按模型分文件夹。"""
        d = rt.workflow_display_dir(CONFIG)
        if not os.path.isdir(d):
            messagebox.showwarning("工作流目录不存在", d)
            return
        if not rt.open_path("dir", d):
            messagebox.showwarning("打不开目录", d)
            return
        self.log("[工作流] 已打开工作流目录：%s" % d, "dim")

    # ---- 输出目录条 ----
    def _build_output_row(self, parent):
        """主页面直达输出目录：显示当前路径 + 一键打开。"""
        card = Panel(parent, outer=BG, pad=(10, 8))
        card.grid(row=3, column=0, sticky="ew", pady=(S(12), 0))
        b = card.body
        tk.Label(b, text="输出目录", bg=CARD, fg=TXT, font=f(10, True)).pack(side="left")
        self.out_btn = RButton(
            b, text="打开输出目录", command=self._open_output_dir, fill=CARD2, fg=TXT,
            outer=CARD, font=f(9), pady=6, minwidth=150)
        self.out_btn.pack(side="right")
        self.out_path = tk.Label(
            b, text=CONFIG.get("output_dir") or "（未配置）", bg=CARD, fg=TXT2, font=f(8),
            anchor="w")
        self.out_path.pack(side="left", fill="x", expand=True, padx=(S(12), S(10)))

    def _open_output_dir(self):
        """打开配置的输出目录（主页面与设置弹窗共用）。"""
        d = (CONFIG.get("output_dir") or "").strip()
        if not d or not os.path.isdir(d):
            messagebox.showwarning("输出目录不存在", d or "（未配置）")
            self.log("[输出] 输出目录不存在：%s" % (d or "（未配置）"), "warn")
            return
        if not rt.open_path("dir", d):
            messagebox.showwarning("打不开目录", d)
            return
        self.log("[输出] 已打开输出目录：%s" % d, "dim")

    # ---- 设置弹窗 ----
    def _open_settings_window(self):
        win = self._settings_win
        if win is not None and win.winfo_exists():
            win.deiconify()
            win.lift()
            win.focus_set()
            return
        win = tk.Toplevel(self.root)
        win.title("设置")
        win.configure(bg=BG)
        w, h = S(700), S(540)
        win.geometry("%dx%d+%d+%d" % (w, h,
                                      self.root.winfo_rootx() + S(40),
                                      self.root.winfo_rooty() + S(30)))
        win.minsize(S(560), S(380))
        win.transient(self.root)
        self._settings_win = win

        head = tk.Frame(win, bg=BG)
        head.pack(fill="x", padx=S(16), pady=(S(14), S(4)))
        tk.Label(head, text="设置", bg=BG, fg=TXT, font=f(12, True)).pack(side="left")
        RButton(head, text="关闭", command=win.destroy, fill=CARD2, fg=TXT, outer=BG,
                font=f(9), pady=3).pack(side="right")
        tk.Label(win, text="点「修改」或值行改路径；保存后立即写回启动器配置.json 并复检。",
                 bg=BG, fg=TXT2, font=f(8), anchor="w").pack(fill="x", padx=S(16))

        self.settings = ui_kit.SettingsList(
            win, rt.config_items(CONFIG), outer=BG,
            on_open=self._setting_open, on_save=self._setting_save, budget=S(600))
        self.settings.pack(fill="x", padx=S(16), pady=(S(8), 0))

        row = tk.Frame(win, bg=BG)
        row.pack(fill="x", padx=S(16), pady=(S(12), 0))
        RButton(row, text="打开输入目录", command=lambda: self._open_dir(CONFIG["input_dir"]),
                fill=CARD2, fg=TXT, outer=BG, font=f(9), pady=5,
                stretch=True).pack(side="left", fill="x", expand=True)
        RButton(row, text="打开输出目录", command=self._open_output_dir,
                fill=CARD2, fg=TXT, outer=BG, font=f(9), pady=5,
                stretch=True).pack(side="left", fill="x", expand=True, padx=(S(8), 0))

    def _setting_open(self, key):
        """打开某一项：目录→资源管理器、文件→选中该文件、地址→浏览器。"""
        if not rt.open_path(rt.field_kind(key), CONFIG.get(key, "")):
            messagebox.showwarning("打不开", CONFIG.get(key, "") or "（未配置）")

    def _setting_save(self, key, value):
        """写回配置文件并当场重测。返回错误串＝没存成。"""
        err = rt.save_config(_cfg_path, {key: value})
        if err:
            return err
        CONFIG[key] = value
        if key == "comfy_url":
            self.svc_url.configure(text=value)
        if key == "output_dir":
            self.out_path.configure(text=value or "（未配置）")
        self.log("[设置] %s = %s" % (rt.field_label(key), value), "hi")
        self.log(*rt.probe_line(CONFIG, key))
        self.settings.set_items(rt.config_items(CONFIG))
        if key in ("comfy_dir", "workflow_library_dir", "comfy_workflows_dir"):
            self._refresh_workflows(verbose=True)
        if key in ("comfy_dir", "comfy_py", "deploy_root", "workflow_library_dir"):
            self._refresh_deploy()
        return None

    # ---- 启动后台自检：下载代理 + torch/CUDA ----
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

    # ---- 底：运行日志 ----
    def _build_logpane(self, parent):
        holder = tk.Frame(parent, bg=BG)
        holder.grid(row=4, column=0, sticky="nsew", pady=(S(10), 0))

        pane = Panel(holder, outer=BG, pad=(10, 8))
        pane.pack(fill="both", expand=True)
        b = pane.body

        head = tk.Frame(b, bg=CARD)
        head.pack(fill="x", pady=(0, S(6)))
        tk.Label(head, text="运行日志", bg=CARD, fg=TXT, font=f(10, True)).pack(side="left")
        LinkButton(head, text="清空", command=self.clear_log, bg=CARD,
                   font=f(9)).pack(side="right")
        tk.Frame(b, height=1, bg=BORDER).pack(fill="x")

        self.logtxt = LogView(
            b, logq=self.logq, sink=self.logfile, strip=strip_ansi,
            tag_for=rt.tag_for, on_line=self._maybe_progress,
        )
        self.logtxt.pack(fill="both", expand=True)

        tk.Frame(b, height=1, bg=BORDER).pack(fill="x")
        foot = tk.Frame(b, bg=CARD)
        foot.pack(fill="x", pady=(S(6), 0))
        self.pbar = ProgressBar(foot, outer=CARD)
        self.pbar.pack(fill="x")
        stat = tk.Frame(foot, bg=CARD)
        stat.pack(fill="x", pady=(S(4), 0))
        tk.Label(stat, text="进度", bg=CARD, fg=TXT2, font=f(8)).pack(side="left")
        self.pct_lab = tk.Label(stat, text="空闲", bg=CARD, fg=TXT2, font=f(8))
        self.pct_lab.pack(side="right")

    # ================================================================ 小工具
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
        root.after 就不再续上，日志与状态刷新会永久停摆。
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
        pct = max(0, min(100, pct))
        self.pbar.set(pct)
        self.pct_lab.configure(text="%d%%" % pct)

    # ================================================================ 后台探测
    def _probe_loop(self):
        if self._closing:
            return
        # JobRunner 同名防重入：上一轮没结束就跳过，不会越堆越多线程。
        self.jobs.submit(
            "probe",
            self.service.probe_once,
            on_done=self._apply_probe,
            on_error=lambda e, tb: self.log("[服务] 探测异常：%r" % e, "err"),
        )
        self.root.after(5000, self._probe_loop)

    def _apply_probe(self, st):
        alive, starting, own = st.alive, st.starting, st.own
        if alive:
            self.svc_pill.configure(text="运行中", fg=GREEN)
        elif starting:
            self.svc_pill.configure(text="启动中…", fg=AMBER)
        else:
            self.svc_pill.configure(text="未运行", fg=MUTED)
        parts = []
        if alive and st.version:
            parts.append("v%s" % st.version)
        if st.gpu:
            parts.append(st.gpu)
        parts.append(rt.profile_label(CONFIG.get("vram_profile")) + "档")
        self.stat_lab.configure(text=" · ".join(parts))
        if starting:
            self.btn_primary.set_text("启动中…")
            self.btn_primary.set_state("disabled")
        elif alive:
            self.btn_primary.set_text("重启服务")
            self.btn_primary.set_state("normal")
        else:
            self.btn_primary.set_text("启动服务")
            self.btn_primary.set_state("normal")
        self.btn_stop.set_state("normal" if (own or alive) else "disabled")

    # ================================================================ 退出
    def on_close(self):
        """退出流程：先问完所有确认，再置 _closing 并清理。

        顺序很重要：_closing 为真时 _drain_log 不再续排心跳；如果先置位再弹
        确认框，用户在"部署还在跑"选取消后日志/状态回调会永久停摆，而且之前
        已经答应的"关闭服务"也已产生副作用。先收集所有选择，确认退出后再执行。
        """
        close_service = False
        if self.service.own:
            close_service = messagebox.askyesno("关闭服务", "要一并关闭 ComfyUI 服务吗？")
        deploy_busy = self.deploy.busy()
        if deploy_busy:
            if not messagebox.askyesno("部署还在跑",
                                       "安装/下载还没结束，退出会中断它。确定退出吗？"):
                return
        update = getattr(self, "update", None)
        if update is not None and update.busy():
            if not messagebox.askyesno("更新还在进行",
                                       "下载/更新还没完成，退出会取消。确定退出吗？"):
                return

        self._closing = True
        self.jobs.shutdown()                   # 先拒绝新任务，避免退出清理期间又派发后台工作
        if update is not None:
            update.shutdown()
        self.service.shutdown(close_service)   # 禁止再拉起；按选择终止自有服务
        if deploy_busy:
            self.deploy.shutdown()     # 登记表里的 PowerShell / curl 全部按进程树清理
        self.logfile.close()          # 落盘旁路：退出前 flush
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
