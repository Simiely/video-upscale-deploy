# -*- coding: utf-8 -*-
"""工作流库用例（纯逻辑，不起 ComfyUI、不推送）。

v1.8.0 起启动器只做工作流浏览与管理：这里守的是"认格式 / 数节点 / 读文件"，
以及下拉按引擎过滤的口径。
"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import 运行时 as rt  # noqa: E402


class TestGraphDetect(unittest.TestCase):
    def test_api格式(self):
        self.assertFalse(rt.is_ui_graph({"1": {"class_type": "KSampler", "inputs": {}}}))

    def test_ui格式(self):
        self.assertTrue(rt.is_ui_graph({"nodes": [{"id": 1}], "links": []}))

    def test_裹在api里的ui格式(self):
        self.assertTrue(rt.is_ui_graph({"api": {"nodes": [{"id": 1}]}}))

    def test_非dict(self):
        self.assertFalse(rt.is_ui_graph([]))
        self.assertFalse(rt.is_ui_graph(None))

    def test_节点计数(self):
        api = {"1": {}, "2": {}, "3": {}}
        self.assertEqual(rt.api_node_count(api), 3)
        self.assertEqual(rt.api_node_count({"nodes": [{}, {}]}), 2)
        self.assertEqual(rt.api_node_count({"api": {"nodes": [{}]}}), 1)
        self.assertEqual(rt.api_node_count(None), 0)


class TestEngineFilter(unittest.TestCase):
    def _ctl(self):
        from controllers.workflow import WorkflowController
        return WorkflowController(
            {}, [{"id": "f1", "engine": "flashvsr", "name": "FlashVSR · 2x"},
                 {"id": "s1", "engine": "seedvr2", "name": "SeedVR2 · 1080p"}],
            config_path="", log=lambda *a, **k: None)

    def test_按引擎过滤内置与扫描项(self):
        c = self._ctl()
        c.scanned = {"FlashVSR-放大2x.json": None, "SeedVR2-1080p.json": None,
                     "随手存.json": None}
        self.assertEqual(c.names("flashvsr"),
                         ["FlashVSR · 2x", "FlashVSR-放大2x.json", "随手存.json"])

    def test_手动加载的图不分引擎都可见(self):
        c = self._ctl()
        c.local = {"MiniMax-H3-I2V.json": {}}
        self.assertIn("MiniMax-H3-I2V.json", c.names("flashvsr"))


class TestReadWorkflow(unittest.TestCase):
    def test_文件不存在(self):
        data, err = rt.read_workflow(os.path.join(tempfile.gettempdir(), "不存在的图.json"))
        self.assertIsNone(data)
        self.assertIn("不存在", err)

    def test_坏JSON(self):
        p = os.path.join(tempfile.mkdtemp(), "bad.json")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("{不是 json")
        data, err = rt.read_workflow(p)
        self.assertIsNone(data)
        self.assertIn("解析失败", err)

    def test_正常读取(self):
        p = os.path.join(tempfile.mkdtemp(), "ok.json")
        with open(p, "w", encoding="utf-8") as fh:
            json.dump({"1": {"class_type": "X"}}, fh)
        data, err = rt.read_workflow(p)
        self.assertEqual(err, "")
        self.assertIn("1", data)

    def test_内容不是对象(self):
        p = os.path.join(tempfile.mkdtemp(), "list.json")
        with open(p, "w", encoding="utf-8") as fh:
            json.dump([1, 2], fh)
        data, err = rt.read_workflow(p)
        self.assertIsNone(data)
        self.assertIn("不是 JSON 对象", err)


if __name__ == "__main__":
    unittest.main()
