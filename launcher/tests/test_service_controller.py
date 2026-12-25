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
        if self.rc is None:
            self.rc = 1


class FakeJobs:
    """只记录任务，不自动执行（避免把 reader / 5 分钟等待循环同步跑起来）。"""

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
        closing=lambda: getattr(ctl, "_test_closing", False),
        set_primary=primary.append,
    )
    return ctl, logs, notes, posted, primary, jobs


def run_job(jobs, index=0):
    _name, fn = jobs.calls[index]
    return fn()


def flush(posted):
    while posted:
        posted.pop(0)()


class TestServiceController(unittest.TestCase):
    def test_公共入口只派发后台任务不阻塞(self):
        ctl, _, _, _, _, jobs = make()
        with mock.patch.object(ctl, "comfy_alive") as alive, \
             mock.patch("controllers.service.subprocess.Popen") as popen:
            self.assertTrue(ctl.start())
            self.assertTrue(ctl.open_web())
            self.assertTrue(ctl.stop())
            self.assertTrue(ctl.restart())
        self.assertEqual(alive.call_count, 0)
        self.assertEqual(popen.call_count, 0)
        self.assertEqual([n for n, _ in jobs.calls], ["svc_action"] * 4)

    def test_启动在后台拉起进程并回主线程更新按钮(self):
        ctl, _, notes, posted, primary, jobs = make()
        fake = FakeProc()
        with mock.patch("controllers.service.os.path.exists", return_value=True), \
             mock.patch("controllers.service.rt.http_json", return_value=None), \
             mock.patch("controllers.service.rt.comfy_env", return_value={"A": "1"}), \
             mock.patch("controllers.service.subprocess.Popen", return_value=fake) as popen:
            ctl.start()
            run_job(jobs)
        self.assertIs(ctl.proc, fake)
        self.assertTrue(ctl.starting)
        self.assertEqual(primary, [])          # 后台线程只能投递，不能直接碰按钮
        flush(posted)
        self.assertEqual(primary, [False])
        self.assertEqual(notes, [])
        cmd = popen.call_args.args[0]
        self.assertIn("main.py", cmd)
        self.assertNotIn("--output-directory", cmd)   # 输出目录为空时不加参数
        self.assertEqual(jobs.calls[0][0], "svc_action")
        self.assertTrue(jobs.calls[1][0].startswith("svc_reader-"))
        self.assertTrue(jobs.calls[2][0].startswith("svc_wait_ready-"))

    def test_启动前已就绪不重复拉起(self):
        ctl, logs, _, _, _, jobs = make()
        with mock.patch("controllers.service.rt.http_json",
                        return_value={"system": {}, "devices": []}):
            ctl.start()
            run_job(jobs)
        self.assertIsNone(ctl.proc)
        self.assertEqual([n for n, _ in jobs.calls], ["svc_action"])
        self.assertTrue(any("已在运行" in m for m, _ in logs))

    def test_找不到解释器时弹窗且不拉起(self):
        ctl, _, notes, posted, primary, jobs = make()
        with mock.patch("controllers.service.rt.http_json", return_value=None), \
             mock.patch("controllers.service.os.path.exists", return_value=False):
            ctl.start()
            run_job(jobs)
        self.assertIsNone(ctl.proc)
        self.assertEqual([n for n, _ in jobs.calls], ["svc_action"])
        self.assertEqual(primary, [])
        self.assertEqual(notes, [])              # 弹窗也必须经 post 回主线程
        flush(posted)
        self.assertEqual(notes[0][0], "error")

    def test_外部服务停止在后台执行(self):
        ctl, _, _, _, _, jobs = make()
        with mock.patch.object(ctl, "comfy_alive", return_value=True), \
             mock.patch("controllers.service.rt.stop_external") as stop_ext:
            ctl.stop()
            run_job(jobs)
        stop_ext.assert_called_once()

    def test_自己拉起的服务重启走后台并重新拉起(self):
        ctl, _, _, posted, primary, jobs = make()
        old = FakeProc(rc=None)
        new = FakeProc(rc=None)
        ctl.proc = old
        with mock.patch("controllers.service.rt.http_json", return_value=None), \
             mock.patch("controllers.service.os.path.exists", return_value=True), \
             mock.patch("controllers.service.rt.comfy_env", return_value={}), \
             mock.patch("controllers.service.subprocess.Popen", return_value=new):
            ctl.restart()
            run_job(jobs)
        self.assertTrue(old.terminated)
        self.assertIs(ctl.proc, new)
        self.assertEqual([n for n, _ in jobs.calls][:3],
                         ["svc_action", "svc_reader-1234", "svc_wait_ready-1234"])
        flush(posted)
        self.assertEqual(primary, [False])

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

    def test_打开网页时服务没跑就先启动且不重复探测(self):
        ctl, _, _, _, _, jobs = make()
        with mock.patch.object(ctl, "comfy_alive", return_value=False) as alive, \
             mock.patch.object(ctl, "_do_start") as start:
            ctl.open_web()
            run_job(jobs)
        alive.assert_called_once()
        start.assert_called_once_with(assume_not_alive=True)

    def test_停止态探测不调用nvidia_smi(self):
        ctl, _, _, _, _, _ = make()
        with mock.patch("controllers.service.rt.http_json", return_value=None), \
             mock.patch.object(ctl, "_gpu_by_nvidia_smi") as gpu:
            st = ctl.probe_once()
        gpu.assert_not_called()
        self.assertFalse(st.alive)

    def test_退出后挂起动作不会再拉起服务(self):
        ctl, _, _, _, _, jobs = make()
        ctl.shutdown(close_service=False)
        with mock.patch("controllers.service.rt.http_json", return_value=None), \
             mock.patch("controllers.service.os.path.exists", return_value=True), \
             mock.patch("controllers.service.subprocess.Popen") as popen:
            self.assertFalse(ctl.start())
            ctl._do_start()
        self.assertEqual(popen.call_count, 0)
        self.assertEqual(jobs.calls, [])

    def test_退出按选择结束自有服务(self):
        ctl, _, _, _, _, _ = make()
        own = FakeProc(rc=None)
        ctl.proc = own
        ctl.shutdown(close_service=True)
        self.assertTrue(own.terminated)
        own2 = FakeProc(rc=None)
        ctl2, _, _, _, _, _ = make()
        ctl2.proc = own2
        ctl2.shutdown(close_service=False)
        self.assertFalse(own2.terminated)


if __name__ == "__main__":
    unittest.main()