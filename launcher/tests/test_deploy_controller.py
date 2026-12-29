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
from 运行时 import ProcessRegistry  # noqa: E402


class FakeJobs:
    def __init__(self):
        self.calls = []
        self.busy = set()

    def submit(self, name, fn, *, on_done=None, on_error=None):
        self.calls.append((name, fn))
        return True

    def is_busy(self, name):
        return name in self.busy


class FakeProc:
    def __init__(self, returncode=0, lines=()):
        self.returncode = returncode
        self.stdout = list(lines)
        self.pid = 4321
        self.terminated = False

    def poll(self):
        return None if self.returncode is None else self.returncode

    def wait(self):
        return self.returncode

    def terminate(self):
        self.terminated = True
        if self.returncode is None:
            self.returncode = 1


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

    def test_退出清理全部登记子进程(self):
        ctl, _, _, _, _, _ = make()
        killed = []
        ctl._children = ProcessRegistry(kill=lambda pid: killed.append(pid) or True)
        p = FakeProc(None)
        p.pid = 5566
        ctl._children.add(p)
        ctl.running = True
        self.assertTrue(ctl.busy())
        ctl.shutdown()
        self.assertIn(5566, killed)
        self.assertFalse(ctl.running)
        self.assertFalse(ctl.busy())

    def test_下载把登记表传给hf_pull(self):
        ctl, _, _, _, _, _ = make()
        item = {"key": "k", "name": "模型", "hf": "repo", "root": "comfy_dir",
                "check": ["a.bin"], "expect": [5], "sha256": [None]}
        ctl.running = True
        with mock.patch("controllers.deploy.dl.hf_paths_of", return_value=["a.bin"]), \
             mock.patch("controllers.deploy.dl.expects_of", return_value=[5]), \
             mock.patch("controllers.deploy.dl.sha256_of", return_value=[None]), \
             mock.patch("controllers.deploy.dw.hf_pull",
                        return_value=(True, 5, "ok")) as pull:
            ctl._run_download(item, ctl.config["comfy_dir"])
        self.assertIs(pull.call_args.kwargs["registry"], ctl._children)

    def test_下载在关闭登记表后不再拉起hf_pull(self):
        ctl, logs, _, _, _, _ = make()
        ctl._children.shutdown()
        item = {"key": "k", "name": "模型", "hf": "repo", "root": "comfy_dir",
                "check": ["a.bin"], "expect": [5], "sha256": [None]}
        ctl.running = True
        with mock.patch("controllers.deploy.dl.hf_paths_of", return_value=["a.bin"]), \
             mock.patch("controllers.deploy.dl.expects_of", return_value=[5]), \
             mock.patch("controllers.deploy.dl.sha256_of", return_value=[None]), \
             mock.patch("controllers.deploy.dw.hf_pull") as pull:
            ctl._run_download(item, ctl.config["comfy_dir"])
        pull.assert_not_called()
        self.assertFalse(ctl.running)
        self.assertTrue(any("已取消" in m for m, _ in logs))

    def test_内置安装器同样传登记表(self):
        ctl, _, _, _, _, _ = make()
        ctl.running = True
        with mock.patch("controllers.deploy.dw.install_ffmpeg",
                        return_value=(True, "ok")) as inst:
            ctl._run_builtin({"key": "ffmpeg", "name": "ffmpeg"})
        self.assertIs(inst.call_args.kwargs["registry"], ctl._children)
        self.assertFalse(ctl.running)

    def test_盘点与工作流同步经控制器路由(self):
        ctl, _, _, _, _, _ = make()
        rows = [("k", "模型", "缺失", "", 5, 0, "")]
        with mock.patch("controllers.deploy.dw.deploy_inventory",
                        return_value=rows) as inv, \
             mock.patch("controllers.deploy.dw.auto_sync_workflows",
                        return_value=(1, 2, "ok")) as sync:
            self.assertIs(ctl.inventory(), rows)
            self.assertEqual(ctl.sync_workflows(), (1, 2, "ok"))
        inv.assert_called_once_with(ctl.config)
        sync.assert_called_once_with(ctl.config)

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

    def test_云端预设同步提交后台任务(self):
        ctl, logs, _, _, _, jobs = make()
        self.assertTrue(ctl.sync_workflows_remote(manual=True))
        self.assertEqual(jobs.calls[-1][0], "workflows_remote")
        self.assertTrue(any("正在检查 GitHub 云端预设" in m for m, _ in logs))

        jobs.busy.add("workflows_remote")
        n = len(jobs.calls)
        self.assertFalse(ctl.sync_workflows_remote(manual=True))
        self.assertEqual(len(jobs.calls), n)
        self.assertTrue(any("正在进行" in m for m, _ in logs))

    def test_云端预设同步成功刷新并记日志(self):
        ctl, logs, _, _, _, _ = make()
        synced = []
        ctl.on_workflows_synced = lambda: synced.append(True)
        with mock.patch("controllers.deploy.ps.sync_remote",
                        return_value=(1, 1, 2, 2, "云端预设目录")) as remote:
            res = ctl._run_remote_sync(True)
            ctl._remote_sync_done(res)
        remote.assert_called_once_with(ctl.config, proxy=mock.ANY)
        self.assertTrue(res["ok"])
        self.assertEqual(synced, [True])
        self.assertTrue(any("云端预设已同步：新增 1，更新 1，下载 2 份" in m
                            for m, _ in logs))

    def test_云端预设同步失败回退本地内置(self):
        ctl, logs, _, _, _, _ = make()
        synced = []
        ctl.on_workflows_synced = lambda: synced.append(True)
        with mock.patch("controllers.deploy.ps.sync_remote",
                        side_effect=RuntimeError("network down")), \
             mock.patch("controllers.deploy.dw.auto_sync_workflows",
                        return_value=(2, 0, "local")) as local:
            res = ctl._run_remote_sync(True)
            ctl._remote_sync_done(res)
        local.assert_called_once_with(ctl.config)
        self.assertFalse(res["ok"])
        self.assertEqual(res["local_added"], 2)
        self.assertEqual(synced, [True])
        self.assertTrue(any("已回退本地内置" in m for m, _ in logs))
        self.assertTrue(any("本地内置补同步：新增 2" in m for m, _ in logs))


if __name__ == "__main__":
    unittest.main()
