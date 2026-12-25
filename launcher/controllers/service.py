# -*- coding: utf-8 -*-
"""ServiceController —— ComfyUI 服务生命周期与探测。

只依赖服务层与标准库；不 import tkinter / ui。
UI 通过构造参数注入：log / notify / post / jobs / closing / set_primary。

线程边界（v1.11.0 起）：
  * 公共 start / stop / restart / open_web 只做任务派发，快速返回；
  * 真正的 HTTP 探测、Popen、等待、进程查杀全部在 JobRunner 的后台线程里跑，
    结果通过 post 回主线程，绝不阻塞 Tk 事件循环；
  * notify / set_primary 永远经 post 回主线程调用（它们是 UI 回调）。
"""
import os
import subprocess
import threading
import time
import webbrowser

import 运行时 as rt
from state import ServiceState, parse_probe
from 运行时 import NO_WINDOW


class ServiceController:
    def __init__(self, config, *, log, notify, post, jobs, closing, set_primary):
        self.config = config
        self.log = log
        self.notify = notify          # notify("error"|"warning", 标题, 内容)，仅主线程调
        self.post = post              # 投递回主线程，通常是 uiqueue.put
        self.jobs = jobs              # JobRunner
        self.closing = closing        # () -> bool
        self.set_primary = set_primary  # (enabled: bool) -> None，仅主线程调

        self.proc = None
        self.starting = False
        self.state = ServiceState()
        self._nvsmi_ok = True
        self._closed = False
        self._spawn_lock = threading.Lock()

    @property
    def own(self):
        return self.proc is not None and self.proc.poll() is None

    def comfy_env(self):
        return rt.comfy_env(self.config)

    def comfy_alive(self):
        """本机 ComfyUI 是否在跑（绕开系统代理，见 运行时.http_json）。"""
        return rt.http_json(self.config["comfy_url"] + "/system_stats") is not None

    # ---------------------------------------------------------------- 公共入口（只派发，不阻塞）
    def primary_service(self):
        if self.state.alive:
            self.restart()
        else:
            self.start()

    def start(self):
        return self._dispatch("start")

    def stop(self):
        return self._dispatch("stop")

    def restart(self):
        return self._dispatch("restart")

    def open_web(self):
        return self._dispatch("open_web")

    def _dispatch(self, action):
        if self._closed:
            self.log("[服务] 启动器正在退出，已忽略操作")
            return False
        ok = self.jobs.submit(
            "svc_action",
            lambda a=action: self._run_action(a),
            on_error=lambda e, tb: self.log("[服务] 操作异常：%r" % e, "err"),
        )
        if not ok:
            self.log("[服务] 已有服务操作在进行，请稍候…", "dim")
        return ok

    def _run_action(self, action):
        if self._closed:
            return
        if action == "start":
            self._do_start()
        elif action == "restart":
            self._do_restart()
        elif action == "stop":
            self._do_stop()
        elif action == "open_web":
            self._do_open_web()

    # ---------------------------------------------------------------- 后台实现
    def _do_start(self, assume_not_alive=False):
        if self._closed:
            return
        if self.starting:
            self.log("[服务] ComfyUI 正在启动中，请稍候…")
            return
        if self.own:
            self.log("[服务] ComfyUI 已在本程序运行")
            return
        if not assume_not_alive and self.comfy_alive():
            self.log("[服务] ComfyUI 已在运行，不用重复启动")
            return
        if not os.path.exists(self.config["comfy_py"]):
            self._notify_ui("error", "找不到 ComfyUI", self.config["comfy_py"])
            return

        out_dir = self.config["output_dir"]
        if out_dir:
            try:
                os.makedirs(out_dir, exist_ok=True)   # ComfyUI 只会用不会建，目录缺了写不进去
            except OSError as e:
                self.log("[服务] 输出目录建不出来（%s），这次改用 ComfyUI 默认：%r" % (out_dir, e), "warn")
                out_dir = ""
        cmd = [self.config["comfy_py"], "-u", "main.py",
               "--disable-pinned-memory", "--disable-async-offload", "--reserve-vram", "1"]
        if out_dir:
            # 工作流里的 filename_prefix 是相对路径，基准必须显式指到界面显示的输出根
            cmd += ["--output-directory", out_dir]

        with self._spawn_lock:
            if self._closed or self.closing():
                return
            self.starting = True
            self._set_primary_ui(False)
            self.log("[服务] 正在启动 ComfyUI（首次加载约 15~60 秒）…", "hi")
            try:
                self.proc = subprocess.Popen(
                    cmd,
                    cwd=self.config["comfy_dir"], env=self.comfy_env(),
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, encoding="utf-8", errors="replace", bufsize=1,
                    creationflags=NO_WINDOW)
            except Exception as e:
                self.starting = False
                self._set_primary_ui(True)
                self._notify_ui("error", "启动失败", repr(e))
                return
        self.jobs.submit("svc_reader-%s" % self.proc.pid, self._reader)
        self.jobs.submit("svc_wait_ready-%s" % self.proc.pid, self._wait_ready)

    def _do_stop(self):
        if self._closed:
            return
        if self.own:
            self.log("[服务] 正在停止 ComfyUI…", "hi")
            try:
                self.proc.terminate()
            except Exception as e:
                self.log("[服务] 停止失败：%r" % e, "err")
            return
        if not self.comfy_alive():
            self.log("[服务] ComfyUI 没在运行")
            return
        # 不是自己拉起的也照样能停（v1.2.13）：按命令行找到它的进程再结束。
        self.log("[服务] 服务不是本程序拉起的，正在定位它的进程…", "hi")
        rt.stop_external(self.config, self.log)

    def _do_restart(self):
        if self._closed:
            return
        if self.starting:
            self.log("[服务] 正在启动中，稍候再重启")
            return
        if self.own:
            self.log("[服务] 重启中：先停后起…", "hi")
            self._restart_own_worker()
            return
        if not self.comfy_alive():
            self.log("[服务] ComfyUI 没在运行，直接启动…", "dim")
            self._do_start(assume_not_alive=True)
            return
        self.log("[服务] 服务不是本程序拉起的，先停外部进程再启动…", "hi")
        self._restart_ext_worker()

    def _do_open_web(self):
        if self._closed:
            return
        if not self.comfy_alive():
            self._do_start(assume_not_alive=True)
            return
        if self._closed or self.closing():
            return
        webbrowser.open(self.config["comfy_url"])

    def _restart_own_worker(self):
        p = self.proc
        try:
            p.terminate()
        except Exception as e:
            self.log("[服务] 停止失败：%r" % e, "err")
        for _ in range(40):                       # 最多等 20 秒退化
            if self._closed or self.closing():
                return
            if p.poll() is not None and not self.comfy_alive():
                break
            time.sleep(0.5)
        if self._closed or self.closing():
            return
        if p.poll() is not None and self.starting:
            self.starting = False
        self._do_start(assume_not_alive=True)

    def _restart_ext_worker(self):
        """外部拉起的服务也能重启（v1.2.13）：结束它的进程，等退出后走正常启动。"""
        rt.stop_external(self.config, self.log)
        for _ in range(40):                       # 最多等 20 秒，等外部服务真退出
            if self._closed or self.closing():
                return
            if not self.comfy_alive():
                break
            time.sleep(0.5)
        if self._closed or self.closing():
            return
        self._do_start(assume_not_alive=True)

    def _reader(self):
        p = self.proc
        try:
            for line in p.stdout:
                self.log("[ComfyUI] " + line.rstrip())
        except Exception:
            pass          # 管道被断（进程被杀 / 句柄失效）：下面 p.wait() 会把 rc 报出来
        rc = p.wait()
        if p is self.proc:                # 老进程的收尾别把新进程的"启动中"清掉
            self.starting = False
        if not self.closing():
            self.log("[服务] ComfyUI 进程退出，rc=%s" % rc)

    def _wait_ready(self):
        p = self.proc
        for _ in range(100):                     # 最多 5 分钟
            if self.closing() or self._closed or p is not self.proc:
                return
            if self.comfy_alive():
                if self.closing() or self._closed:
                    return
                self.starting = False
                self.log("[服务] ✅ ComfyUI 已就绪：%s" % self.config["comfy_url"], "ok")
                webbrowser.open(self.config["comfy_url"])   # 非 Tk 调用，后台线程可直接开浏览器
                return
            if p.poll() is not None:
                self.starting = False
                return
            time.sleep(3)
        self.starting = False
        self.log("[服务] ⚠️ 5 分钟内未就绪，请看日志排查", "warn")

    # ---------------------------------------------------------------- 退出路径
    def shutdown(self, close_service=True):
        """退出路径：禁止再拉起服务；按用户选择决定是否结束自有进程。

        即使 close_service=False（保留 ComfyUI 继续跑），也会置 _closed，
        防止挂在后台的 svc_action 在窗口关闭后又把服务拉起来。
        """
        with self._spawn_lock:
            self._closed = True
        if close_service:
            self.terminate_own()

    def terminate_own(self):
        """只结束本程序拉起的进程，不弹窗。"""
        if self.own:
            try:
                self.proc.terminate()
            except Exception:
                pass      # 退出路径上不补救，避免"退出时报错"比问题本身更烦人

    # ---------------------------------------------------------------- 探测与 UI 回写
    def _notify_ui(self, kind, title, msg):
        if not self.closing():
            self.post(lambda: self.notify(kind, title, msg))

    def _set_primary_ui(self, enabled):
        if not self.closing():
            self.post(lambda: self.set_primary(enabled))

    def probe_once(self):
        """后台线程：只采集状态，返回 ServiceState（不碰控件）。"""
        d = rt.http_json(self.config["comfy_url"] + "/system_stats")
        # 服务停着且不是本程序在启动时，不必每 5 秒起一次 nvidia-smi 子进程：
        # 界面此时没有显存可显示，空闲探测省掉一次完整进程创建。
        gpu = self._gpu_by_nvidia_smi() if (d is None and (self.own or self.starting)) else ""
        self.state = parse_probe(d, own=self.own, starting=self.starting, gpu=gpu)
        return self.state

    def _gpu_by_nvidia_smi(self):
        """读显存；本机没有 nvidia-smi 就记住，别每 5 秒白起一个进程。"""
        if not self._nvsmi_ok:
            return ""
        text, ok = rt.gpu_by_nvidia_smi()
        self._nvsmi_ok = ok
        return text