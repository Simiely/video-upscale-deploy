# -*- coding: utf-8 -*-
"""TaskController —— FlashVSR / SeedVR2 批量任务。

界面仍在主程序（运行按钮 / 进度条 / 日志区）；本控制器只负责起 PowerShell
子进程、把日志回传、结束时复位界面状态。

依赖方向：controllers → 运行时；不 import tkinter / ui。
"""
import subprocess
import time

import 运行时 as rt
from 运行时 import NO_WINDOW, ps_quote


class TaskController:
    def __init__(self, config, *, log, post, jobs, notify, set_task_ui):
        self.config = config
        self.log = log                  # (msg, tag=None) -> None
        self.post = post                # 投递回主线程，通常是 uiqueue.put
        self.jobs = jobs                # JobRunner
        self.notify = notify            # notify("warning"|"error", 标题, 内容)
        self.set_task_ui = set_task_ui  # (busy: bool, name: str="") -> None，仅主线程

        self.proc = None
        self.name = ""

    @property
    def busy(self):
        return self.proc is not None and self.proc.poll() is None

    def run_ps(self, title, script, arglist):
        """跑一个引擎批量脚本；上一个任务没结束就拒绝重入。"""
        if self.busy:
            self.notify("warning", "有任务在跑", "当前任务：%s\n等它结束再开新的" % self.name)
            return
        args = " ".join(a if a.startswith("-") else ps_quote(a) for a in arglist)
        # 用 $LASTEXITCODE 而不是 $?：$? 只看「最后一条语句有没有报错」，而 .ps1 里的
        # 失败是 `exit 1` / `throw`，且中间可能跑过退出码非 0 但结果正常的原生命令。
        # 先清零再取，才能拿到脚本自己的退出码。
        cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
               "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
               "$env:PYTHONIOENCODING='utf-8';"
               "$global:LASTEXITCODE = 0; & %s %s; exit $LASTEXITCODE" % (ps_quote(script), args)]
        self.log("")
        self.log("═" * 60, "dim")
        self.log("▶ %s" % title, "hi")
        self.log("  %s" % " ".join(cmd[4:]), "dim")
        try:
            proc = subprocess.Popen(
                cmd, cwd=self.config["deploy_root"], env=rt.comfy_env(self.config),
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
                creationflags=NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
        except Exception as e:
            self.notify("error", "启动失败", repr(e))
            return
        self.proc = proc
        self.name = title
        self.set_task_ui(True, title)
        self.jobs.submit("task", lambda: self._reader(proc, title))

    def terminate(self):
        """退出路径：结束正在跑的任务进程（不弹窗）。"""
        p = self.proc
        if p is not None and p.poll() is None:
            try:
                p.terminate()
            except Exception:
                pass      # 正在退出：进程可能已经自己结束了，此时弹窗/写日志都没意义

    def _reader(self, p, title):
        """后台线程：逐行回传 stdout，结束后记退出码并复位界面。"""
        t0 = time.time()
        try:
            for line in p.stdout:
                self.log("  " + line.rstrip())
        except Exception as e:
            self.log("[读取日志异常] %r" % e, "err")
        rc = p.wait()
        el = time.time() - t0
        self.log("■ %s 结束：rc=%s，用时 %.0f 分 %.0f 秒" % (title, rc, el // 60, el % 60),
                 "ok" if rc == 0 else "err")
        if rc == 0:
            self.log("  输出目录：%s" % self.config["output_dir"], "ok")
        if p is self.proc:                 # 迟到的收尾别把下一个任务的状态清掉
            self.proc = None
            self.name = ""
        self.post(lambda: self.set_task_ui(False))
