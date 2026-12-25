# -*- coding: utf-8 -*-
"""JobRunner —— 后台任务统一入口。

线程里只跑 fn；结果/异常通过 post 投递回主线程执行，后台线程不碰 Tk。
同名任务未结束时重复 submit 会被拒绝，用来替代散落的 _xxx_busy 标志。
"""
import threading
import traceback


class JobRunner:
    def __init__(self, post):
        self._post = post                 # 通常是 self.uiqueue.put
        self._busy = set()
        self._lock = threading.Lock()
        self._closed = False

    @property
    def closed(self):
        with self._lock:
            return self._closed

    def shutdown(self):
        """退出路径：拒绝新任务，返回仍在运行的任务名（不强杀线程，靠 daemon 退出）。"""
        with self._lock:
            self._closed = True
            return sorted(self._busy)

    def is_busy(self, name):
        with self._lock:
            return name in self._busy

    def submit(self, name, fn, *, on_done=None, on_error=None):
        """返回 False 表示同名任务还在跑或已关闭；True 表示已启动。"""
        with self._lock:
            if self._closed or name in self._busy:
                return False
            self._busy.add(name)

        def run():
            try:
                try:
                    result = fn()
                except Exception as exc:      # 后台异常不能静默消失
                    err = exc                 # except 结束会删掉 exc，先转存再进 lambda
                    tb = traceback.format_exc()
                    if on_error is not None:
                        self._post(lambda: on_error(err, tb))
                else:
                    if on_done is not None:
                        self._post(lambda: on_done(result))
            finally:
                with self._lock:
                    self._busy.discard(name)

        try:
            threading.Thread(target=run, daemon=True, name="job-%s" % name).start()
        except Exception:
            with self._lock:
                self._busy.discard(name)
            raise
        return True
