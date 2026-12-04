# -*- coding: utf-8 -*-
"""DeployController 单测：不跑真实安装、不连网。"""
import os
import sys
import tempfile
import unittest
from unittest import mock

LAUNCHER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, LAUNCHER)

from controllers.deploy import DeployController  # noqa: E402


class FakeJobs:
    def __init__(self):
        self.calls = []

    def submit(self, name, fn, *, on_done=None, on_error=None):
        self.calls.append((name, fn))
        return True


class FakeProc:
    def __init__(self, returncode=0, lines=()):
        self.returncode = returncode
        self.stdout = list(lines)

    def wait(self):
        return self.returncode


def make(config=None):
    logs, rows, refreshed, restored = [], [], [], []
    jobs = FakeJobs()
    tmp = tempfile.mkdtemp()
    cfg = {"deploy_root": tmp, "comfy_dir": tmp, "output_dir": tmp}
    cfg.update(config or {})

    def post(fn):
        fn()                              # 模拟主线程：立即执行投递的回调

    ctl = DeployController(
        cfg,
        log=lambda msg, tag=None: logs.append((msg, tag)),
        post=post,
        jobs=jobs,
        set_row=lambda key, text: rows.append((key, text)),
        refresh=lambda: refreshed.append(True),
        on_restored=lambda: restored.append(True),
        closing=lambda: False,
    )
    return ctl, logs, rows, refreshed, restored, jobs


class TestDeployController(unittest.TestCase):
    def test_安装_脚本不存在不启动(self):
        ctl, logs, _, _, _, jobs = make()
        ctl.install("k", "missing.ps1")
        self.assertFalse(ctl.running)
        self.assertEqual(jobs.calls, [])
        self.assertTrue(any("找不到安装脚本" in m for m, _ in logs))

    def test_安装_提交后台任务(self):
        ctl, _, _, _, _, jobs = make()
        script = os.path.join(ctl.config["deploy_root"], "x.ps1")
        open(script, "w", encoding="utf-8").close()
        with mock.patch("controllers.deploy.dl.by_key", return_value=None):
            ctl.install("k", "x.ps1")
        self.assertTrue(ctl.running)
        self.assertEqual([n for n, _ in jobs.calls], ["deploy"])

    def test_安装_磁盘不足被拦截(self):
        ctl, _, _, _, _, jobs = make()
        script = os.path.join(ctl.config["deploy_root"], "x.ps1")
        open(script, "w", encoding="utf-8").close()
        with mock.patch("controllers.deploy.dl.by_key", return_value={"name": "x"}), \
             mock.patch.object(ctl, "_disk_gate", return_value=False):
            ctl.install("k", "x.ps1")
        self.assertFalse(ctl.running)
        self.assertEqual(jobs.calls, [])

    def test_安装完成清理状态并刷新(self):
        ctl, logs, _, refreshed, _, _ = make()
        fake = FakeProc(0, ["line\n"])
        ctl.running = True
        with mock.patch("controllers.deploy.subprocess.Popen", return_value=fake):
            ctl._run_install("k", os.path.join(ctl.config["deploy_root"], "x.ps1"))
        self.assertFalse(ctl.running)
        self.assertIsNone(ctl.proc)
        self.assertEqual(refreshed, [True])
        self.assertTrue(any("完成" in m for m, _ in logs))

    def test_同名任务运行中拒绝(self):
        ctl, logs, _, _, _, jobs = make()
        ctl.running = True
        ctl.install("k", "x.ps1")
        self.assertEqual(jobs.calls, [])
        self.assertTrue(any("已有任务在跑" in m for m, _ in logs))

    def test_内置安装器未知名称不启动(self):
        ctl, logs, _, _, _, jobs = make()
        with mock.patch("controllers.deploy.dl.by_key",
                        return_value={"name": "x", "installer": "other"}):
            ctl.install_builtin("k")
        self.assertFalse(ctl.running)
        self.assertEqual(jobs.calls, [])
        self.assertTrue(any("未知的内置安装器" in m for m, _ in logs))

    def test_下载使用公开根目录解析(self):
        ctl, _, _, _, _, jobs = make()
        item = {"key": "k", "name": "模型", "hf": "repo", "root": "comfy_dir",
                "check": [], "expect": [], "sha256": []}
        with mock.patch("controllers.deploy.dl.by_key", return_value=item), \
             mock.patch("controllers.deploy.dw.resolve_deploy_root",
                        return_value=ctl.config["comfy_dir"]) as resolve, \
             mock.patch.object(ctl, "_disk_gate", return_value=True):
            ctl.download("k")
        self.assertTrue(resolve.called)
        self.assertTrue(ctl.running)
        self.assertEqual([n for n, _ in jobs.calls], ["deploy"])

    def test_恢复完成刷新并重扫(self):
        ctl, logs, _, _, restored, _ = make()
        ctl.running = True
        with mock.patch("controllers.deploy.dw.restore_workflows",
                        return_value=(2, 1, "工作流目录")):
            ctl._run_restore({"key": "wf", "name": "工作流", "restore": True})
        self.assertFalse(ctl.running)
        self.assertEqual(restored, [True])
        self.assertTrue(any("新复制 2 个" in m for m, _ in logs))

    def test_进度更新行并每十个百分点记日志(self):
        ctl, logs, rows, _, _, _ = make()
        ctl._reset_progress()
        ctl.item_progress("k", "下载", 50, 100)
        self.assertTrue(rows[-1][1].startswith("下载 50%"))
        self.assertTrue(any("50%" in m for m, _ in logs))
        n = len(logs)
        ctl.item_progress("k", "下载", 55, 100)
        self.assertEqual(len(logs), n)       # 不足 10% 不刷日志
        ctl.item_progress("k", "下载", 60, 100)
        self.assertEqual(len(logs), n + 1)


if __name__ == "__main__":
    unittest.main()
