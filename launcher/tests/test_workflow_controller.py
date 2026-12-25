# -*- coding: utf-8 -*-
"""WorkflowController 单测：只扫描目录、判断画布格式，不连 ComfyUI。"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from controllers.workflow import WorkflowController  # noqa: E402


def make(files):
    d = tempfile.mkdtemp()
    for name, data in files.items():
        with open(os.path.join(d, name), "w", encoding="utf-8") as fh:
            if isinstance(data, str):
                fh.write(data)
            else:
                json.dump(data, fh)
    return WorkflowController({"comfy_workflows_dir": d}), d


class TestWorkflowController(unittest.TestCase):
    def test_扫描只收_json并按名排序(self):
        ctl, d = make({"b.json": {"nodes": []}, "a.json": {"nodes": []},
                       "忽略.txt": "x"})
        names, err = ctl.scan()
        self.assertEqual(err, "")
        self.assertEqual(names, ["a.json", "b.json"])
        self.assertEqual(ctl.scanned, ["a.json", "b.json"])

    def test_目录不存在返回错误(self):
        ctl = WorkflowController({"comfy_workflows_dir": os.path.join(tempfile.gettempdir(),
                                                                    "不存在的目录-xyz")})
        names, err = ctl.scan()
        self.assertEqual(names, [])
        self.assertIn("不存在", err)

    def test_bad_names识别API图与坏JSON(self):
        ctl, _ = make({
            "ok.json": {"nodes": [{"id": 1}], "links": []},
            "api.json": {"1": {"class_type": "KSampler", "inputs": {}}},
            "bad.json": "{不是 json",
        })
        ctl.scan()
        self.assertEqual(sorted(ctl.bad_names()), ["api.json", "bad.json"])

    def test_空目录没有异常项(self):
        ctl, _ = make({})
        ctl.scan()
        self.assertEqual(ctl.bad_names(), [])

    def test_递归扫描模型子文件夹并跳过备份目录(self):
        ctl, d = make({})
        for sub, name in ((("FlashVSR",), "a.json"),
                          (("Kandinsky",), "b.json"),
                          (("_backup",), "old.json")):
            folder = os.path.join(d, *sub)
            os.makedirs(folder, exist_ok=True)
            with open(os.path.join(folder, name), "w", encoding="utf-8") as fh:
                if name == "b.json":
                    json.dump({"1": {"class_type": "X"}}, fh)   # API：异常
                else:
                    json.dump({"nodes": []}, fh)
        names, err = ctl.scan()
        self.assertEqual(err, "")
        self.assertEqual(names, ["FlashVSR/a.json", "Kandinsky/b.json"])
        self.assertEqual(ctl.bad_names(), ["Kandinsky/b.json"])


if __name__ == "__main__":
    unittest.main()
