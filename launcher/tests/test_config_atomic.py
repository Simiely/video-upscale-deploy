# -*- coding: utf-8 -*-
"""save_config 原子写回归：成功合并写回、失败不破坏原文件且清理临时件。"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

LAUNCHER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, LAUNCHER)

from 运行时.配置 import save_config  # noqa: E402


class TestSaveConfigAtomic(unittest.TestCase):
    def test_合并写回并保留其它键(self):
        d = tempfile.mkdtemp()
        path = os.path.join(d, "启动器配置.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"_说明": "保留我", "comfy_url": "http://old"}, fh)
        self.assertIsNone(save_config(path, {"comfy_url": "http://new"}))
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["_说明"], "保留我")
        self.assertEqual(data["comfy_url"], "http://new")
        self.assertFalse(any(n.endswith(".tmp") for n in os.listdir(d)))

    def test_写入失败不破坏原文件并清理临时件(self):
        d = tempfile.mkdtemp()
        path = os.path.join(d, "启动器配置.json")
        original = '{"comfy_url": "http://old"}\n'
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(original)
        with mock.patch("运行时.配置.json.dump", side_effect=OSError("disk full")):
            err = save_config(path, {"comfy_url": "http://new"})
        self.assertIn("写入配置失败", err)
        with open(path, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), original)
        self.assertEqual(os.listdir(d), ["启动器配置.json"])


if __name__ == "__main__":
    unittest.main()