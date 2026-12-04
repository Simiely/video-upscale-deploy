# -*- coding: utf-8 -*-
"""TaskController 单测：不起真实 PowerShell 进程。"""
import os
import sys
import unittest
from unittest import mock

LAUNCHER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, LAUNCHER)

from controllers.tasks import TaskController  # noqa: E402
from 运行时 import ps_quote  # noqa: E402


class FakeProc:
    def __init__(self, rc=0, lines=()):
        self.rc = rc
        self.stdout = list(lines)
        self.terminated = False

    def poll(self):
        return self.rc

    def wait(self):
        return self.rc

    def terminate(self):
        self.terminated = True


class SyncJobs:
    """submit 立即在当前线程跑 fn，等价于任务瞬间结束。"""

    def __init__(self):
        self.calls = []

    def submit(self, name, fn, *, on_done=None, on_error=None):
        self.calls.append(name)
        fn()
        return True


def make(config=None):
    logs, notes, posted, ui = [], [], [], []
    jobs = SyncJobs()
    cfg = {
        "deploy_root": r"C:\AI\video-upscale-deploy",
        "output_dir": r"E:\VideoUpscale\output",
    }
    cfg.update(config or {})
    ctl = TaskController(
        cfg,
        log=lambda msg, tag=None: logs.append((msg, tag)),
        post=posted.append,
        jobs=jobs,
        notify=lambda kind, title, msg: notes.append((kind, title, msg)),
        set_task_ui=lambda busy, name="": ui.append((busy, name)),
    )
    return ctl, logs, notes, posted, ui, jobs


class TestTaskController(unittest.TestCase):
    def test_命令用LASTEXITCODE并给路径加引号(self):
        ctl, _, _, _, _, jobs = make()
        fake = FakeProc(rc=0)
        script = r"C:\AI\my root\02-FlashVSR\批量放大.ps1"
        with mock.patch("controllers.tasks.subprocess.Popen", return_value=fake) as popen, \
             mock.patch("controllers.tasks.rt.comfy_env", return_value={"A": "1"}):
            ctl.run_ps("测试任务", script, ["-InputPath", r"E:\a b\v.mp4", "-Scale", "4"])
        cmd = popen.call_args.args[0]
        self.assertEqual(cmd[:5], ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                                   "-Command"])
        self.assertIn("$global:LASTEXITCODE = 0; & %s " % ps_quote(script), cmd[5])
        self.assertIn("-InputPath %s" % ps_quote(r"E:\a b\v.mp4"), cmd[5])
        self.assertIn("-Scale %s" % ps_quote("4"), cmd[5])   # 值一律加引号
        kwargs = popen.call_args.kwargs
        self.assertEqual(kwargs["cwd"], ctl.config["deploy_root"])
        self.assertEqual(kwargs["env"], {"A": "1"})
        self.assertTrue(kwargs["creationflags"] & 0x00000200)   # CREATE_NEW_PROCESS_GROUP
        self.assertEqual(jobs.calls, ["task"])

    def test_任务未结束时拒绝重入(self):
        ctl, logs, notes, _, ui, jobs = make()
        ctl.proc = FakeProc(rc=None)
        ctl.name = "正在跑的任务"
        with mock.patch("controllers.tasks.subprocess.Popen") as popen:
            ctl.run_ps("新任务", r"C:\x\批量放大.ps1", [])
        popen.assert_not_called()
        self.assertEqual(notes, [("warning", "有任务在跑",
                                  "当前任务：正在跑的任务\n等它结束再开新的")])
        self.assertEqual(jobs.calls, [])
        self.assertEqual(ui, [])
        self.assertEqual(logs, [])

    def test_读完日志复位界面并回报退出码(self):
        ctl, logs, notes, posted, ui, _ = make()
        fake = FakeProc(rc=0, lines=["第一行\n", "第二行\r\n", "\n"])
        with mock.patch("controllers.tasks.subprocess.Popen", return_value=fake), \
             mock.patch("controllers.tasks.rt.comfy_env", return_value={}):
            ctl.run_ps("FlashVSR 放大", r"C:\x\批量放大.ps1", [])
        # run_ps 立刻置忙
        self.assertEqual(ui[0], (True, "FlashVSR 放大"))
        # 日志逐行加两个空格、去掉行尾空白
        self.assertIn(("  第一行", None), logs)
        self.assertIn(("  第二行", None), logs)
        # 结束行带 ok 标签 + 输出目录
        self.assertTrue(any("■ FlashVSR 放大 结束：rc=0" in m and tag == "ok" for m, tag in logs))
        self.assertIn(("  输出目录：E:\\VideoUpscale\\output", "ok"), logs)
        # 界面复位走主线程队列
        self.assertEqual(len(posted), 1)
        posted[0]()
        self.assertEqual(ui[-1], (False, ""))
        self.assertIsNone(ctl.proc)
        self.assertEqual(ctl.name, "")
        self.assertEqual(notes, [])

    def test_非零退出不报输出目录(self):
        ctl, logs, _, _, _, _ = make()
        fake = FakeProc(rc=1, lines=[])
        with mock.patch("controllers.tasks.subprocess.Popen", return_value=fake), \
             mock.patch("controllers.tasks.rt.comfy_env", return_value={}):
            ctl.run_ps("SeedVR2 放大", r"C:\x\批量放大.ps1", [])
        self.assertTrue(any("rc=1" in m and tag == "err" for m, tag in logs))
        self.assertFalse(any(m.startswith("  输出目录：") for m, _ in logs))

    def test_启动失败弹错误不占忙(self):
        ctl, _, notes, _, ui, jobs = make()
        with mock.patch("controllers.tasks.subprocess.Popen", side_effect=OSError("boom")), \
             mock.patch("controllers.tasks.rt.comfy_env", return_value={}):
            ctl.run_ps("测试任务", r"C:\x\批量放大.ps1", [])
        self.assertEqual(notes, [("error", "启动失败", "OSError('boom')")])
        self.assertIsNone(ctl.proc)
        self.assertEqual(ui, [])
        self.assertEqual(jobs.calls, [])

    def test_terminate只结束还在跑的进程(self):
        ctl, _, _, _, _, _ = make()
        running = FakeProc(rc=None)
        ctl.proc = running
        ctl.terminate()
        self.assertTrue(running.terminated)

        done = FakeProc(rc=0)
        ctl.proc = done
        ctl.terminate()
        self.assertFalse(done.terminated)


if __name__ == "__main__":
    unittest.main()
