# -*- coding: utf-8 -*-
"""WorkflowController 单测：不连 ComfyUI、不跑真实转换。"""
import os
import sys
import tempfile
import unittest
from unittest import mock

LAUNCHER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, LAUNCHER)

from controllers.workflow import WorkflowController  # noqa: E402


class FakeJobs:
    def __init__(self, run=False):
        self.calls = []
        self.busy = set()
        self.run = run

    def is_busy(self, name):
        return name in self.busy

    def submit(self, name, fn, *, on_done=None, on_error=None):
        if name in self.busy:
            return False
        self.calls.append((name, fn))
        if self.run:
            fn()
        return True


def make(jobs=None, alive=True, workflows=None):
    logs = []
    ctl = WorkflowController(
        {"comfy_url": "http://127.0.0.1:8188"},
        workflows or [],
        config_path=os.path.join(tempfile.gettempdir(), "launcher-test-wf.json"),
        log=lambda msg, tag=None: logs.append((msg, tag)),
        jobs=jobs or FakeJobs(),
        comfy_alive=lambda: alive,
    )
    return ctl, logs


class TestWorkflowController(unittest.TestCase):
    def test_节点定义只取一次(self):
        ctl, _ = make()
        with mock.patch("controllers.workflow.rt.http_json",
                        return_value={"A": {}}) as http:
            self.assertEqual(ctl.object_info(), {"A": {}})
            self.assertEqual(ctl.object_info(), {"A": {}})
        http.assert_called_once()

    def test_节点定义取不到时告警(self):
        ctl, logs = make()
        with mock.patch("controllers.workflow.rt.http_json", return_value=None):
            self.assertIsNone(ctl.object_info())
        self.assertTrue(any("拿不到节点定义" in m for m, _ in logs))

    def test_API图直接深拷贝(self):
        ctl, _ = make()
        data = {"1": {"class_type": "X"}}
        with mock.patch("controllers.workflow.rt.is_ui_graph", return_value=False):
            api, why = ctl.ready_api(data, "wf")
        self.assertEqual(api, data)
        self.assertIsNot(api, data)
        self.assertEqual(why, "")

    def test_UI图转换并按key缓存(self):
        ctl, _ = make()
        data = {"nodes": []}
        with mock.patch("controllers.workflow.rt.is_ui_graph", return_value=True), \
             mock.patch.object(ctl, "object_info", return_value={"A": {}}), \
             mock.patch("controllers.workflow.rt.ui_to_api",
                        return_value=({"1": {}}, "")) as convert:
            api, why = ctl.ready_api(data, "wf")
            self.assertEqual(api, {"1": {}})
            self.assertEqual(why, "")
            ctl.ready_api(data, "wf")
        convert.assert_called_once()
        self.assertIn("wf", ctl.api_cache)

    def test_内置方案按patch覆盖并注入输入(self):
        ctl, logs = make()
        wf = {"id": "x", "patch": {"A": {"k": 1}}}
        with mock.patch("controllers.workflow.rt.pick_api", return_value=("p", "音轨说明")), \
             mock.patch("controllers.workflow.rt.load_api", return_value=({"A": {}}, None)), \
             mock.patch("controllers.workflow.rt.apply_patch", return_value=1), \
             mock.patch("controllers.workflow.rt.apply_input", return_value=1), \
             mock.patch("controllers.workflow.rt.apply_input_image", return_value=(0, "")), \
             mock.patch.object(ctl, "_object_info", return_value=None), \
             mock.patch("controllers.workflow.rt.apply_prompt", return_value=1) as prompt:
            api, why = ctl.api_for(None, wf, "video.mp4", None, "提示词")
        self.assertEqual(api, {"A": {}})
        self.assertEqual(why, "音轨说明")
        prompt.assert_called_once()
        self.assertTrue(any("覆盖 1 处参数" in m for m, _ in logs))

    def test_推送成功后记日志(self):
        jobs = FakeJobs(run=True)
        ctl, logs = make(jobs)
        with mock.patch.object(ctl, "api_for", return_value=({"1": {}}, "")), \
             mock.patch("controllers.workflow.rt.http_post_json", return_value=None):
            ok = ctl.push(False, {"id": "x"}, "方案", "", "提示词")
        self.assertTrue(ok)
        self.assertEqual([n for n, _ in jobs.calls], ["wf_push"])
        self.assertTrue(any("已推送「方案」" in m for m, _ in logs))

    def test_推送中拒绝重入(self):
        jobs = FakeJobs()
        jobs.busy.add("wf_push")
        ctl, logs = make(jobs)
        self.assertFalse(ctl.push(False, {}, "方案", "", ""))
        self.assertEqual(jobs.calls, [])
        self.assertTrue(any("请稍候" in m for m, _ in logs))

    def test_预热点转换后缓存(self):
        jobs = FakeJobs(run=True)
        ctl, logs = make(jobs)
        with mock.patch("controllers.workflow.rt.is_ui_graph", return_value=True), \
             mock.patch.object(ctl, "object_info", return_value={}), \
             mock.patch("controllers.workflow.rt.ui_to_api",
                        return_value=({"1": {}}, "")):
            self.assertTrue(ctl.preheat("wf", {"nodes": []}))
        self.assertIn("wf", ctl.api_cache)
        self.assertTrue(any("已就绪" in m for m, _ in logs))

    def test_下拉名包含内置本地扫描和别名(self):
        ctl, _ = make(workflows=[{"name": "内置", "id": "a", "steps": []}])
        ctl.local["本地.json"] = {}
        ctl.scanned["扫描.json"] = None
        ctl.alias["本地.json"] = "备注"
        self.assertEqual(ctl.names(), ["内置", "备注", "扫描.json"])

    def test_选择内置方案清掉本地状态(self):
        ctl, _ = make(workflows=[{"name": "方案", "id": "a", "steps": [1, 2]}])
        ctl.loaded_api = {"1": {}}
        ctl.cur_src = "x.json"
        kind, wf, name, data, n = ctl.select("方案")
        self.assertEqual(kind, "builtin")
        self.assertIs(wf, ctl.workflows[0])
        self.assertEqual(n, 2)
        self.assertIsNone(ctl.loaded_api)
        self.assertEqual(ctl.active_id, "a")

    def test_选择扫描图按需读盘并缓存(self):
        ctl, _ = make()
        ctl.scanned["x.json"] = None
        with mock.patch("controllers.workflow.rt.workflows_dir", return_value="C:/wf"), \
             mock.patch("controllers.workflow.rt.read_workflow",
                        return_value=({"nodes": []}, "")), \
             mock.patch("controllers.workflow.rt.api_node_count", return_value=3):
            kind, wf, name, data, n = ctl.select("x.json")
        self.assertEqual(kind, "local")
        self.assertEqual(n, 3)
        self.assertEqual(ctl.cur_src, "x.json")
        self.assertIs(ctl.loaded_api, data)
        self.assertIs(ctl.scanned["x.json"], data)

    def test_加载路径并设为当前(self):
        ctl, _ = make()
        with mock.patch("controllers.workflow.rt.read_workflow",
                        return_value=({"nodes": []}, "")), \
             mock.patch("controllers.workflow.rt.api_node_count", return_value=4):
            name, data, n, err = ctl.load_path("C:/wf/foo.json")
        self.assertEqual(name, "foo.json")
        self.assertEqual(n, 4)
        self.assertEqual(err, "")
        self.assertEqual(ctl.cur_src, "foo.json")
        self.assertIs(ctl.local["foo.json"], data)

    def test_扫描返回新增数量(self):
        ctl, _ = make()
        ctl.local["已加载.json"] = {}
        with mock.patch("controllers.workflow.rt.scan_workflows",
                        return_value=(["已加载.json", "新.json"], "")):
            names, fresh, err = ctl.scan()
        self.assertEqual(names, ["已加载.json", "新.json"])
        self.assertEqual(fresh, 1)
        self.assertEqual(err, "")
        self.assertIn("新.json", ctl.scanned)

    def test_备注保存成功(self):
        ctl, _ = make()
        with mock.patch("controllers.workflow.rt.save_config", return_value="") as save:
            err = ctl.set_alias("a.json", "别名")
        self.assertEqual(err, "")
        self.assertEqual(ctl.alias["a.json"], "别名")
        self.assertEqual(ctl.config["wf_alias"], ctl.alias)
        save.assert_called_once()

    def test_加载画布委托运行时(self):
        ctl, _ = make()
        with mock.patch("controllers.workflow.rt.load_to_comfy",
                        return_value=(True, "已加载")) as load:
            ok, msg = ctl.load_canvas("wf", {"id": "x"}, {"nodes": []})
        self.assertTrue(ok)
        self.assertEqual(msg, "已加载")
        load.assert_called_once()


if __name__ == "__main__":
    unittest.main()
