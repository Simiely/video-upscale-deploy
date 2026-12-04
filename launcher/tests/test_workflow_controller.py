# -*- coding: utf-8 -*-
"""WorkflowController 单测：工作流库的扫描 / 选择 / 读取 / 备注（不连 ComfyUI）。"""
import os
import sys
import tempfile
import unittest
from unittest import mock

LAUNCHER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, LAUNCHER)

from controllers.workflow import WorkflowController  # noqa: E402


def make(workflows=None):
    logs = []
    ctl = WorkflowController(
        {"comfy_url": "http://127.0.0.1:8188"},
        workflows or [],
        config_path=os.path.join(tempfile.gettempdir(), "launcher-test-wf.json"),
        log=lambda msg, tag=None: logs.append((msg, tag)),
    )
    return ctl, logs


class TestWorkflowController(unittest.TestCase):
    def test_下拉名包含内置本地扫描和别名(self):
        ctl, _ = make(workflows=[{"name": "内置", "id": "a", "steps": []}])
        ctl.local["本地.json"] = {}
        ctl.scanned["扫描.json"] = None
        ctl.alias["本地.json"] = "备注"
        self.assertEqual(ctl.names(), ["内置", "备注", "扫描.json"])

    def test_按引擎过滤内置与扫描项(self):
        ctl, _ = make(workflows=[
            {"name": "内置A", "id": "a", "engine": "flashvsr", "steps": []},
            {"name": "内置B", "id": "b", "engine": "seedvr2", "steps": []},
        ])
        ctl.scanned["x-flashvsr.json"] = None
        ctl.scanned["y-seedvr2.json"] = None
        self.assertEqual(ctl.names("flashvsr"), ["内置A", "x-flashvsr.json"])
        self.assertEqual(ctl.names("seedvr2"), ["内置B", "y-seedvr2.json"])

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


if __name__ == "__main__":
    unittest.main()
