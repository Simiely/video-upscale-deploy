# -*- coding: utf-8 -*-
"""UpdateController —— 启动器在线更新：检查、下载校验、准备替换。

依赖方向：controllers → 在线更新 / 部署下载 / 运行时；不 import tkinter / ui。
所有界面回调都经 post 投递回主线程，后台线程绝不直接碰控件。
"""
import os
import shutil
import socket
import sys
import threading
import time

import 在线更新 as up
import 部署下载 as dw

JOB_CHECK = "update_check"
JOB_DOWNLOAD = "update_download"
RELEASE_URL = up.RELEASE_URL


class UpdateController:
    def __init__(self, config, *, log, post, jobs, closing, app_version, on_event,
                 app_dir=None, installed=None, release_url=RELEASE_URL):
        self.config = config
        self.log = log
        self.post = post
        self.jobs = jobs
        self.closing = closing
        self.app_version = up.normalize_version(app_version)
        self.on_event = on_event
        self.release_url = release_url
        self.app_dir = app_dir or self._default_app_dir()
        self.installed = up.running_from_install() if installed is None else bool(installed)
        self.info = None
        self._last_result = None
        self._manual_check = False
        self._cancel = threading.Event()
        self._closed = False
        self._progress_mark = (-1, 0.0)

    @staticmethod
    def _default_app_dir():
        if getattr(sys, "frozen", False):
            return os.path.dirname(sys.executable)
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    # ---------------------------------------------------------------- 状态
    def busy(self):
        return self.jobs.is_busy(JOB_CHECK) or self.jobs.is_busy(JOB_DOWNLOAD)

    def has_update(self):
        return bool(self.info and isinstance(self._last_result, dict)
                    and self._last_result.get("status") == "available")

    def _emit(self, kind, payload=None):
        self.post(lambda: self.on_event(kind, payload))

    # ---------------------------------------------------------------- 检查
    def check(self, manual=False):
        """检查更新；manual=True 时错误/已是最新/不支持都会发事件给 UI 提示。"""
        if self._closed or self.closing():
            return False
        if self.busy() or self.jobs.is_busy(JOB_CHECK):
            if manual:
                self._emit("busy", {"manual": True})
            return False
        self._manual_check = bool(manual)
        if not self.installed:
            if manual:
                self._emit("unsupported", {
                    "manual": True,
                    "message": "源码运行不支持原地更新。\n打包版请到 Releases 下载：\n%s"
                               % self.release_url,
                    "release_url": self.release_url,
                })
            return False
        ok = self.jobs.submit(
            JOB_CHECK, self._check_job,
            on_done=self._check_done, on_error=self._check_error)
        if ok:
            if manual:
                self.log("[更新] 正在检查更新…", "dim")
            self._emit("checking", {"manual": bool(manual)})
        elif manual:
            self._emit("busy", {"manual": True})
        return ok

    def _check_job(self):
        override = (os.environ.get("LAUNCHER_UPDATE_MANIFEST") or "").strip()
        urls = up.manifest_urls(override)
        proxy = "" if _is_local(urls[0]) else dw.effective_proxy()
        info = up.fetch_manifest(urls, timeout=15, proxy=proxy)
        if not up.is_newer(info["version"], self.app_version):
            return {"status": "latest", "info": info}
        min_ver = info.get("min_version") or ""
        if min_ver and up.version_parts(self.app_version) < up.version_parts(min_ver):
            return {
                "status": "manual_required",
                "info": info,
                "message": "当前版本 v%s 低于自动更新要求（v%s），请到 Releases 手动下载整包：\n%s"
                           % (self.app_version, min_ver, self.release_url),
            }
        seed = "%s|%s|%s" % (socket.gethostname(), os.environ.get("USERNAME", ""), up.APP_ID)
        if not up.in_rollout(info["version"], info["rollout"], seed):
            return {"status": "latest", "info": info, "rollout_skipped": True}
        return {"status": "available", "info": info}

    def _check_done(self, res):
        self._last_result = res
        status = res.get("status")
        info = res.get("info") or {}
        manual = self._manual_check
        if status == "available":
            self.info = info
            self.log("[更新] 发现新版本 v%s（当前 v%s）" % (info["version"], self.app_version), "hi")
            self._emit("available", {
                "version": info["version"],
                "current": self.app_version,
                "notes": info.get("notes", ""),
                "size": info.get("size", 0),
                "manual": manual,
            })
            return
        if status == "manual_required":
            self.info = None
            self.log("[更新] %s" % res.get("message", ""), "warn")
            self._emit("manual_required", {
                "version": info.get("version", ""),
                "min_version": info.get("min_version", ""),
                "message": res.get("message", ""),
                "manual": manual,
            })
            return
        self.info = None
        if res.get("rollout_skipped"):
            self.log("[更新] v%s 未命中灰度批次，暂不推送" % info.get("version", ""), "dim")
        else:
            self.log("[更新] 已是最新版本 v%s" % self.app_version, "dim")
        self._emit("latest", {
            "version": self.app_version,
            "manual": manual,
            "rollout_skipped": bool(res.get("rollout_skipped")),
        })

    def _check_error(self, exc, _tb):
        self.info = None
        self._last_result = None
        self.log("[更新] 检查更新失败：%s" % exc, "warn")
        self._emit("error", {
            "scope": "check",
            "message": str(exc),
            "manual": self._manual_check,
        })

    # ---------------------------------------------------------------- 下载
    def start_download(self):
        """用户确认后开始下载；完成后发出 ready 事件，由 UI 负责退出并替换。"""
        if self._closed or self.closing():
            return False
        if not self.info:
            self._emit("error", {
                "scope": "download",
                "message": "没有可用的更新信息，请重新检查更新",
                "manual": True,
            })
            return False
        if self.busy():
            self._emit("busy", {"manual": True})
            return False
        self._cancel.clear()
        self._progress_mark = (-1, 0.0)
        ok = self.jobs.submit(
            JOB_DOWNLOAD, self._download_job,
            on_done=self._download_done, on_error=self._download_error)
        if ok:
            self._emit("downloading", {
                "version": self.info["version"],
                "size": self.info["size"],
            })
        return ok

    def _download_job(self):
        info = self.info
        if not info:
            raise up.UpdateError("没有可用的更新信息")
        workdir = up.ensure_update_dir(self.app_dir)
        dest = os.path.join(workdir, "update.zip")
        try:
            os.remove(dest)
        except OSError:
            pass
        proxy = dw.effective_proxy()
        up.download_package(
            info, dest, progress=self._progress, cancelled=self._cancel.is_set,
            timeout=30, proxy=proxy)
        staging_exe = up.prepare_staging(dest, workdir)
        return {
            "status": "ready",
            "version": info["version"],
            "staging": os.path.dirname(staging_exe),
            "info": info,
        }

    def _progress(self, cur, total):
        now = time.time()
        pct = int(cur * 100 / total) if total else -1
        last_pct, last_t = self._progress_mark
        if pct == last_pct and now - last_t < 0.15:
            return
        self._progress_mark = (pct, now)
        self.post(lambda c=cur, t=total: self.on_event(
            "progress", {"downloaded": c, "total": t}))

    def _download_done(self, res):
        self.log("[更新] 已下载并校验 v%s，准备重启安装" % res["version"], "ok")
        self._emit("ready", {
            "version": res["version"],
            "staging": res["staging"],
            "info": res["info"],
        })

    def _download_error(self, exc, _tb):
        self._cleanup_partial()
        if self._cancel.is_set() or isinstance(exc, up.UpdateCancelled):
            self.log("[更新] 已取消下载", "dim")
            self._emit("cancelled", {"version": self.info.get("version", "") if self.info else ""})
            return
        self.log("[更新] 下载失败：%s" % exc, "err")
        self._emit("error", {
            "scope": "download",
            "message": str(exc),
            "manual": True,
        })

    def _cleanup_partial(self):
        if not self.app_dir:
            return
        workdir = os.path.join(self.app_dir, "update")
        for name in ("update.zip", "staging", "extract"):
            path = os.path.join(workdir, name)
            try:
                if os.path.isdir(path):
                    shutil.rmtree(path, ignore_errors=True)
                elif os.path.exists(path):
                    os.remove(path)
            except OSError:
                pass

    # ---------------------------------------------------------------- 应用与退出
    def launch_apply(self, staging, version):
        """写入替换脚本并拉起；调用方随后应立即执行退出清理。"""
        if not self.installed:
            raise up.UpdateError("源码运行不支持原地更新")
        return up.apply(self.app_dir, staging, os.getpid(), version)

    def cancel(self):
        self._cancel.set()

    def shutdown(self):
        """窗口退出路径：拒绝新任务并取消下载（线程为 daemon，不阻塞关闭）。"""
        self._closed = True
        self._cancel.set()


def _is_local(url):
    host = (url.split("://", 1)[-1].split("/", 1)[0]).split(":", 1)[0].lower()
    return host in ("localhost", "127.0.0.1", "::1")