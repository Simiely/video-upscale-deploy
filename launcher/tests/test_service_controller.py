# -*- coding: utf-8 -*-
"""ServiceController 单测：不起真实进程、不连网。"""
import os
import sys
import unittest
from unittest import mock

LAUNCHER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, LAUNCHER)

from controllers.service import ServiceController  # noqa: E402


class FakeProc:
    def __init__(self, rc=None):
        self.pid = 1234
        self.rc = rc
        self.stdout = []
        self.terminated = False

    def poll(self):
        return self.rc

    def wait(self):
        return self.rc

    def terminate(self):
        self.terminated = True


class FakeJobs:
    def __init__(self):
        self.calls = []
        self.busy = set()

    def is_busy(self, name):
        return name in self.busy

    def submit(self, name, fn, *, on_done=None, on_error=None):
        self.calls.append((name, fn))
        return True


def make(config=None):
    logs, notes, posted, primary = [], [], [], []
    jobs = FakeJobs()
    cfg = {
        "comfy_url": "http://127.0.0.1:8188",
        "comfy_py": r"C:\comfy\python.exe",
        "comfy_dir": r"C:\comfy",
        "output_dir": "",
    }
    cfg.update(config or {})
    ctl = ServiceController(
        cfg,
        log=lambda msg, tag=None: logs.append((msg, tag)),
        notify=lambda kind, title, msg: notes.append((kind, title, msg)),
        post=posted.append,
        jobs=jobs,
        closing=lambda: False,
        set_primary=primary.append,
    )
    return ctl, logs, notes, posted, primary, jobs


class TestServiceController(unittest.TestCase):
    def test_启动拉起进程并交给后台(self):
        ctl, _, notes, _, primary, jobs = make()
        fake = FakeProc()
        with mock.patch("controllers.service.os.path.exists", return_value=True), \
             mock.patch("controllers.service.rt.http_json", return_value=None), \
             mock.patch("controllers.service.rt.comfy_env", return_value={"A": "1"}), \
             mock.patch("controllers.service.subprocess.Popen", return_value=fake) as popen:
            ctl.start()
        self.assertIs(ctl.proc, fake)
        self.assertTrue(ctl.starting)
        self.assertEqual(primary, [False])
        self.assertEqual(notes, [])
        cmd = popen.call_args.args[0]
        self.assertIn("main.py", cmd)
        self.assertNotIn("--output-directory", cmd)   # 输出目录为空时不加参数
        self.assertTrue(jobs.calls[0][0].startswith("svc_reader-"))
        self.assertTrue(jobs.calls[1][0].startswith("svc_wait_ready-"))

    def test_启动前已就绪不重复拉起(self):
        ctl, logs, _, _, _, jobs = make()
        with mock.patch("controllers.service.rt.http_json",
                        return_value={"system": {}, "devices": []}):
            ctl.start()
        self.assertIsNone(ctl.proc)
        self.assertEqual(jobs.calls, [])
        self.assertTrue(any("已在运行" in m for m, _ in logs))

    def test_找不到解释器时弹窗且不拉起(self):
        ctl, _, notes, _, primary, jobs = make()
        with mock.patch("controllers.service.rt.http_json", return_value=None), \
             mock.patch("controllers.service.os.path.exists", return_value=False):
            ctl.start()
        self.assertIsNone(ctl.proc)
        self.assertEqual(jobs.calls, [])
        self.assertEqual(primary, [])
        self.assertEqual(notes[0][0], "error")

    def test_外部服务停止走后台(self):
        ctl, _, _, _, _, jobs = make()
        with mock.patch.object(ctl, "comfy_alive", return_value=True):
            ctl.stop()
        self.assertEqual([n for n, _ in jobs.calls], ["svc_stop_ext"])

    def test_自己拉起的服务重启走后台(self):
        ctl, _, _, _, _, jobs = make()
        ctl.proc = FakeProc()
        ctl.restart()
        self.assertEqual([n for n, _ in jobs.calls], ["svc_restart"])

    def test_队列停止中拒绝重入(self):
        ctl, logs, _, _, _, jobs = make()
        jobs.busy.add("queue_stop")
        ctl.stop_queue()
        self.assertEqual(jobs.calls, [])
        self.assertTrue(any("请稍候" in m for m, _ in logs))

    def test_队列停止清空并记日志(self):
        ctl, logs, _, _, _, _ = make()
        with mock.patch.object(ctl, "comfy_alive", return_value=True), \
             mock.patch("controllers.service.rt.http_json",
                        return_value={"queue_running": [1], "queue_pending": [2, 3]}), \
             mock.patch("controllers.service.rt.http_post_json", return_value=None):
            ctl._stop_queue_worker()
        self.assertTrue(any("1 个执行中 + 2 个排队中" in m for m, _ in logs))

    def test_探测返回状态并缓存(self):
        ctl, _, _, _, _, _ = make()
        d = {
            "system": {"comfyui_version": "0.3.40"},
            "devices": [{"vram_total": 8 * 2 ** 30, "vram_free": 6 * 2 ** 30}],
        }
        with mock.patch("controllers.service.rt.http_json", return_value=d):
            st = ctl.probe_once()
        self.assertTrue(st.alive)
        self.assertIs(st, ctl.state)
        self.assertEqual(st.version, "0.3.40")
        self.assertEqual(st.gpu, "显存 2.0/8.0G")

    def test_打开网页时服务没跑就先启动(self):
        ctl, _, _, _, _, _ = make()
        with mock.patch.object(ctl, "comfy_alive", return_value=False), \
             mock.patch.object(ctl, "start") as start:
            ctl.open_web()
        start.assert_called_once()


if __name__ == "__main__":
    unittest.main()
