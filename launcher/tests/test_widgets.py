# -*- coding: utf-8 -*-
"""组件单测：ScrollFrame 与 LogView。

只碰 tkinter，不起真实业务；Tk 不可用时整类跳过。
"""
import os
import queue
import sys
import tkinter as tk
import types
import unittest

LAUNCHER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, LAUNCHER)

from ui.theme import BG  # noqa: E402
from ui.controls import LinkButton  # noqa: E402
from ui.widgets import LogView, ScrollFrame  # noqa: E402


class _TkCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if sys.platform == "win32":
            base = sys.base_prefix
            os.environ["TCL_LIBRARY"] = os.path.join(base, "tcl", "tcl8.6")
            os.environ["TK_LIBRARY"] = os.path.join(base, "tcl", "tk8.6")
        try:
            cls.root = tk.Tk()
            cls.root.withdraw()
        except tk.TclError as exc:
            raise unittest.SkipTest("Tk 不可用：%s" % exc)

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()


class TestScrollFrame(_TkCase):
    def test_暴露body与canvas并可滚动(self):
        sf = ScrollFrame(self.root, bg=BG, scrollbar=True, wheel="none")
        sf.pack(fill="both", expand=True)
        for i in range(30):
            tk.Label(sf.body, text="row %d" % i, bg=BG).pack(fill="x")
        self.root.update_idletasks()
        self.assertIs(sf.body.master, sf.canvas)
        self.assertIsNotNone(sf.scrollbar)
        self.assertTrue(sf.canvas.bbox("all"))
        sf.destroy()


class TestLogView(_TkCase):
    def _view(self, **kw):
        q = queue.Queue()
        sink = []
        view = LogView(
            self.root, logq=q, sink=types.SimpleNamespace(write=sink.append),
            strip=lambda s: s.replace("<ANSI>", ""),
            tag_for=lambda line: "err" if "ERR" in line else None,
            **kw
        )
        view.pack(fill="both", expand=True)
        return view, q, sink

    def test_批量排空并按上限裁剪(self):
        view, q, sink = self._view()
        for i in range(2500):
            q.put(("line %d" % i, None))
        while view.drain():
            pass
        self.assertEqual(view.line_count, 2000)
        self.assertEqual(view.get("1.0", "1.0 lineend"), "line 500")
        self.assertEqual(len(sink), 2500)
        self.assertEqual(sink[0], "line 0")
        view.clear()
        self.assertEqual(view.line_count, 0)
        self.assertEqual(view.get("1.0", "end-1c"), "")
        view.destroy()

    def test_ANSI清洗与着色(self):
        view, q, _sink = self._view()
        q.put(("<ANSI>ERR boom", None))
        self.assertTrue(view.drain())
        self.assertEqual(view.get("1.0", "1.0 lineend"), "ERR boom")
        self.assertIn("err", view.tag_names("1.0"))
        view.destroy()

    def test_on_line回调收到清洗后的行(self):
        seen = []
        view, q, _sink = self._view(on_line=seen.append)
        q.put(("<ANSI> hello\n", None))
        view.drain()
        self.assertEqual(seen, [" hello"])
        view.destroy()


class TestLinkButton(_TkCase):
    def test_可键盘聚焦且可触发(self):
        calls = []
        btn = LinkButton(self.root, "清空", lambda: calls.append(1), bg=BG)
        self.assertNotEqual(str(btn.cget("takefocus")), "0")
        btn.invoke()
        self.assertEqual(calls, [1])
        btn.destroy()


if __name__ == "__main__":
    unittest.main()
