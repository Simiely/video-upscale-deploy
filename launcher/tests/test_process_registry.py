# -*- coding: utf-8 -*-
"""ProcessRegistry 单测：登记、关闭、幂等、进程树兜底。"""
import os
import sys
import unittest

LAUNCHER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, LAUNCHER)

from 运行时.进程 import ProcessRegistry  # noqa: E402


class FakeProc:
    def __init__(self, pid, alive=True):
        self.pid = pid
        self.alive = alive
        self.terminated = False

    def poll(self):
        return None if self.alive else 0

    def terminate(self):
        self.terminated = True
        self.alive = False


class TestProcessRegistry(unittest.TestCase):
    def test_关闭时杀掉全部存活进程且幂等(self):
        killed = []
        reg = ProcessRegistry(kill=lambda pid: killed.append(pid) or True)
        p1, p2 = FakeProc(101), FakeProc(102)
        dead = FakeProc(103, alive=False)
        self.assertTrue(reg.add(p1))
        self.assertTrue(reg.add(p2))
        self.assertTrue(reg.add(dead))
        self.assertEqual([p.pid for p in reg.active()], [101, 102])
        reg.shutdown()
        self.assertTrue(reg.closed)
        self.assertEqual(killed, [101, 102])       # 已退出进程不重复杀
        self.assertEqual(reg.active(), [])
        reg.shutdown()
        self.assertEqual(killed, [101, 102])       # 幂等

    def test_关闭后再登记立即杀掉并拒绝(self):
        killed = []
        reg = ProcessRegistry(kill=lambda pid: killed.append(pid) or True)
        reg.shutdown()
        p = FakeProc(201)
        self.assertFalse(reg.add(p))
        self.assertEqual(killed, [201])
        self.assertEqual(reg.active(), [])

    def test_进程树杀失败时回退terminate(self):
        reg = ProcessRegistry(kill=lambda pid: False)
        p = FakeProc(301)
        reg.add(p)
        reg.shutdown()
        self.assertTrue(p.terminated)


if __name__ == "__main__":
    unittest.main()