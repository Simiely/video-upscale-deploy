# -*- coding: utf-8 -*-
"""工作流库用例（纯逻辑，不起 ComfyUI、不推送）。

v1.9.0 起启动器只扫描目录并报告格式：这里守的是"认格式 / 数节点 / 读文件"。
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
