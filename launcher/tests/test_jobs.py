# -*- coding: utf-8 -*-
"""JobRunner 单测：完成、异常、同名任务防重入。"""
import os
import queue
import sys
import threading
import unittest

LAUNCHER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, LAUNCHER)

from controllers.jobs import JobRunner  # noqa: E402


class TestJobRunner(unittest.TestCase):
    def test_完成回调回到post队列(self):
        post = queue.Queue()
        runner = JobRunner(post.put)
        done = []
        self.assertTrue(runner.submit("x", lambda: 42, on_done=done.append))
        post.get(timeout=2)()
        self.assertEqual(done, [42])

    def test_异常交给on_error(self):
        post = queue.Queue()
        runner = JobRunner(post.put)
        errors = []

        def boom():
            raise ValueError("bad")

        self.assertTrue(runner.submit("x", boom, on_error=lambda e, tb: errors.append((e, tb))))
        post.get(timeout=2)()
        self.assertIsInstance(errors[0][0], ValueError)
        self.assertIn("ValueError", errors[0][1])

    def test_同名任务未结束拒绝重入(self):
        post = queue.Queue()
        runner = JobRunner(post.put)
        started = threading.Event()
        gate = threading.Event()

        def slow():
            started.set()
            gate.wait(2)
            return 1

        self.assertTrue(runner.submit("slow", slow, on_done=lambda _: None))
        self.assertTrue(started.wait(2))
        self.assertTrue(runner.is_busy("slow"))
        self.assertFalse(runner.submit("slow", slow))
        gate.set()
        post.get(timeout=2)()
        for _ in range(50):
            if not runner.is_busy("slow"):
                break
            threading.Event().wait(0.01)
        self.assertFalse(runner.is_busy("slow"))

    def test_关闭后拒绝新任务且幂等(self):
        post = queue.Queue()
        runner = JobRunner(post.put)
        ran = []
        self.assertEqual(runner.shutdown(), [])
        self.assertTrue(runner.closed)
        self.assertFalse(runner.submit("x", lambda: ran.append(1)))
        self.assertEqual(ran, [])
        self.assertEqual(runner.shutdown(), [])    # 幂等

    def test_关闭返回仍在运行的任务名(self):
        post = queue.Queue()
        runner = JobRunner(post.put)
        started = threading.Event()
        gate = threading.Event()

        def slow():
            started.set()
            gate.wait(2)

        runner.submit("slow", slow)
        self.assertTrue(started.wait(2))
        self.assertEqual(runner.shutdown(), ["slow"])
        gate.set()
        for _ in range(50):
            if not runner.is_busy("slow"):
                break
            threading.Event().wait(0.01)
        self.assertFalse(runner.is_busy("slow"))


if __name__ == "__main__":
    unittest.main()
