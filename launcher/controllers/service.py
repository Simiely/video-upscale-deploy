# -*- coding: utf-8 -*-
"""ServiceController —— ComfyUI 服务生命周期与探测。

只依赖服务层与标准库；不 import tkinter / ui。
UI 通过构造参数注入：log / notify / post / jobs / closing / set_primary。
"""
import os
import subprocess
import time
import webbrowser

import 运行时 as rt
from state import ServiceState, parse_probe
from 运行时 import NO_WINDOW


class ServiceController:
    def __init__(self, config, *, log, notify, post, jobs, closing, set_primary):
        self.config = config
        self.log = log
        self.notify = notify          # notify("error"|"warning", 标题, 内容)
        self.post = post              # 投递回主线程，通常是 uiqueue.put
        self.jobs = jobs              # JobRunner
        self.closing = closing        # () -> bool
        self.set_primary = set_primary  # (enabled: bool) -> None

        self.proc = None
        self.starting = False
        self.state = ServiceState()
        self._nvsmi_ok = True

    @property
    def own(self):
        return self.proc is not None and self.proc.poll() is None

    def comfy_env(self):
        return rt.comfy_env(self.config)

    def comfy_alive(self):
        """本机 ComfyUI 是否在跑（绕开系统代理，见 运行时.http_json）。"""
        return rt.http_json(self.config["comfy_url"] + "/system_stats") is not None

    def primary_service(self):
        if self.state.alive:
            self.restart()
        else:
            self.start()

    # ---------------------------------------------------------------- 启动 / 停止
    def start(self):
        if self.starting:
            self.log("[服务] ComfyUI 正在启动中，请稍候…")
            return
        if self.own:
            self.log("[服务] ComfyUI 已在本程序运行")
            return
        if self.comfy_alive():
            self.log("[服务] ComfyUI 已在运行，不用重复启动")
            return
        if not os.path.exists(self.config["comfy_py"]):
            self.notify("error", "找不到 ComfyUI", self.config["comfy_py"])
            return
        self.starting = True
        self.set_primary(False)
        self.log("[服务] 正在启动 ComfyUI（首次加载约 15~60 秒）…", "hi")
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
        try:
            self.proc = subprocess.Popen(
                cmd,
                cwd=self.config["comfy_dir"], env=self.comfy_env(),
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
                creationflags=NO_WINDOW)
        except Exception as e:
            self.starting = False
            self.set_primary(True)
            self.notify("error", "启动失败", repr(e))
            return
        self.jobs.submit("svc_reader-%s" % self.proc.pid, self._reader)
        self.jobs.submit("svc_wait_ready-%s" % self.proc.pid, self._wait_ready)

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
            if self.closing() or p is not self.proc:
                return
            if self.comfy_alive():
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

    def stop(self):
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
        # PowerShell 查询要 1~3 秒，进后台，别把界面卡住。
        self.log("[服务] 服务不是本程序拉起的，正在定位它的进程…", "hi")
        self.jobs.submit("svc_stop_ext", lambda: rt.stop_external(self.config, self.log))

    def restart(self):
        if self.starting:
            self.log("[服务] 正在启动中，稍候再重启")
            return
        if self.own:
            self.log("[服务] 重启中：先停后起…", "hi")
            self.jobs.submit("svc_restart", self._restart_worker)
            return
        if not self.comfy_alive():
            self.log("[服务] ComfyUI 没在运行，直接启动…", "dim")
            self.start()
            return
        self.log("[服务] 服务不是本程序拉起的，先停外部进程再启动…", "hi")
        self.jobs.submit("svc_restart_ext", self._restart_ext_worker)

    def _restart_worker(self):
        p = self.proc
        try:
            p.terminate()
        except Exception as e:
            self.log("[服务] 停止失败：%r" % e, "err")
        for _ in range(40):                       # 最多等 20 秒退化
            if self.closing():
                return
            if p.poll() is not None and not self.comfy_alive():
                break
            time.sleep(0.5)
        if not self.closing():
            self.post(self.start)

    def _restart_ext_worker(self):
        """外部拉起的服务也能重启（v1.2.13）：结束它的进程，等退出后走正常启动。"""
        rt.stop_external(self.config, self.log)
        for _ in range(40):                       # 最多等 20 秒，等外部服务真退出
            if self.closing():
                return
            if not self.comfy_alive():
                break
            time.sleep(0.5)
        if not self.closing():
            self.post(self.start)

    def terminate_own(self):
        """退出路径：只结束本程序拉起的进程，不弹窗。"""
        if self.own:
            try:
                self.proc.terminate()
            except Exception:
                pass      # 退出路径上不补救，避免"退出时报错"比问题本身更烦人

    # ---------------------------------------------------------------- 队列
    def stop_queue(self):
        """停掉 ComfyUI 里正在跑的 + 排队中的任务（网络请求放后台）。

        与「停止服务」的区别：这个只走 HTTP，不碰进程。
        """
        if self.jobs.is_busy("queue_stop"):
            self.log("[队列] 正在停止，请稍候", "warn")
            return
        if not self.jobs.submit("queue_stop", self._stop_queue_worker):
            self.log("[队列] 正在停止，请稍候", "warn")

    def _stop_queue_worker(self):
        try:
            if not self.comfy_alive():
                self.log("[队列] ComfyUI 没在运行，没有可停的任务", "warn")
                return
            q = rt.http_json(self.config["comfy_url"] + "/queue") or {}
            running = len(q.get("queue_running") or [])
            pending = len(q.get("queue_pending") or [])
            if not running and not pending:
                self.log("[队列] 当前没有正在跑或排队中的任务", "warn")
                return
            err = rt.http_post_json(self.config["comfy_url"] + "/interrupt", {})
            if err:
                self.log("[队列] 中断当前任务失败：%s" % err, "err")
                return
            err = rt.http_post_json(self.config["comfy_url"] + "/queue", {"clear": True})
            if err:
                self.log("[队列] 已中断当前任务，但清空排队失败：%s" % err, "err")
                return
            self.log("[队列] 已停止 %d 个执行中 + %d 个排队中的任务" % (running, pending), "ok")
        except Exception as e:
            self.log("[队列] 停止失败：%r" % e, "err")

    # ---------------------------------------------------------------- 打开 / 探测
    def open_web(self):
        if not self.comfy_alive():
            self.start()
            return                                  # start 就绪后会自动开网页
        webbrowser.open(self.config["comfy_url"])

    def probe_once(self):
        """后台线程：只采集状态，返回 ServiceState（不碰控件）。"""
        d = rt.http_json(self.config["comfy_url"] + "/system_stats")
        gpu = self._gpu_by_nvidia_smi() if d is None else ""
        self.state = parse_probe(d, own=self.own, starting=self.starting, gpu=gpu)
        return self.state

    def _gpu_by_nvidia_smi(self):
        """读显存；本机没有 nvidia-smi 就记住，别每 5 秒白起一个进程。"""
        if not self._nvsmi_ok:
            return ""
        text, ok = rt.gpu_by_nvidia_smi()
        self._nvsmi_ok = ok
        return text
