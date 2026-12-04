# -*- coding: utf-8 -*-
"""状态层单测：探针解析不依赖 Tk / 网络。"""
import os
import sys
import unittest

LAUNCHER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, LAUNCHER)

from state import parse_probe  # noqa: E402


class TestParseProbe(unittest.TestCase):
    def test_无服务时保留兜底显存文本(self):
        st = parse_probe(None, own=False, starting=True, gpu="显存 1.0/8.0G")
        self.assertFalse(st.alive)
        self.assertTrue(st.starting)
        self.assertEqual(st.gpu, "显存 1.0/8.0G")

    def test_有服务时解析版本与显存(self):
        d = {
            "system": {"comfyui_version": "0.3.40"},
            "devices": [{"vram_total": 8 * 2 ** 30, "vram_free": 6 * 2 ** 30}],
        }
        st = parse_probe(d, own=True)
        self.assertTrue(st.alive)
        self.assertTrue(st.own)
        self.assertEqual(st.version, "0.3.40")
        self.assertEqual(st.gpu, "显存 2.0/8.0G")

    def test_缺字段不抛异常(self):
        st = parse_probe({})
        self.assertTrue(st.alive)
        self.assertEqual(st.version, "?")
        self.assertEqual(st.gpu, "显存 0.0/0.0G")

    def test_设备列表为空也能解析(self):
        st = parse_probe({"devices": [], "system": {}})
        self.assertTrue(st.alive)
        self.assertEqual(st.version, "?")


if __name__ == "__main__":
    unittest.main()
