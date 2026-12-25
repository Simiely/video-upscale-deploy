# -*- coding: utf-8 -*-
"""下载子进程登记 / 取消 / 代理探测回归（不联网、不启真实 curl）。"""
import io
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

LAUNCHER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, LAUNCHER)

import 部署下载 as dw  # noqa: E402
from 运行时.进程 import ProcessRegistry  # noqa: E402


class FakeRegistry:
    def __init__(self):
        self.closed = False
        self.added = []

    def add(self, proc):
        if self.closed:
            return False
        self.added.append(proc)
        return True


class FakeSegmentProc:
    def __init__(self, cmd, stdout=None, stderr=None, creationflags=0):
        r = cmd.index("-r")
        start, end = [int(x) for x in cmd[r + 1].split("-")]
        stdout.write(b"x" * (end - start + 1))
        stdout.flush()
        self.pid = 1000 + len(cmd)
        self.returncode = 0

    def poll(self):
        return 0


class FakeCurlProc:
    def __init__(self):
        self.pid = 777
        self.stdout = io.BytesIO(b"")
        self.alive = True

    def poll(self):
        return None if self.alive else 1


class TestDownloadRegistry(unittest.TestCase):
    def test_gh_download_代理传给探测且已知大小时不探测(self):
        reg = FakeRegistry()
        with mock.patch.object(dw, "gh_mirrors", return_value=["https://github.com/a/b"]), \
             mock.patch.object(dw, "effective_proxy", return_value="http://p:7890"):
            with mock.patch.object(dw, "_probe_total", return_value=10) as probe, \
                 mock.patch.object(dw, "_curl_download",
                                   return_value=(True, 10, "ok")) as curl:
                ok, size, _msg = dw.gh_download("https://github.com/a/b", "d.bin",
                                                expect=10, registry=reg)
            self.assertTrue(ok)
            probe.assert_not_called()
            self.assertIs(curl.call_args.kwargs["registry"], reg)
            with mock.patch.object(dw, "_probe_total", return_value=10) as probe, \
                 mock.patch.object(dw, "_curl_download",
                                   return_value=(True, 10, "ok")):
                ok, _, _ = dw.gh_download("https://github.com/a/b", "d.bin",
                                          registry=reg)
            self.assertTrue(ok)
            probe.assert_called_once_with("https://github.com/a/b", proxy="http://p:7890")

    def test_并行下载每段进程都登记(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        dest = os.path.join(d, "a.bin")
        reg = FakeRegistry()
        with mock.patch.object(dw, "_curl_exe", return_value="curl.exe"), \
             mock.patch.object(dw.subprocess, "Popen", side_effect=FakeSegmentProc):
            ok, size, msg = dw._parallel_download("http://x", dest, 10, 2, None,
                                                  registry=reg)
        self.assertTrue(ok, msg)
        self.assertEqual(size, 10)
        self.assertEqual(len(reg.added), 2)
        self.assertFalse(os.path.exists(dest + ".parts"))

    def test_单连接下载关闭时杀进程并取消(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        dest = os.path.join(d, "a.bin")
        holder = []
        reg = ProcessRegistry(kill=lambda pid: holder[0].__setattr__("alive", False) or True)

        def fake_popen(*_a, **_k):
            proc = FakeCurlProc()
            holder.append(proc)
            return proc

        with mock.patch.object(dw, "_curl_exe", return_value="curl.exe"), \
             mock.patch.object(dw.subprocess, "Popen", side_effect=fake_popen), \
             mock.patch.object(dw.time, "sleep", side_effect=lambda _s: reg.shutdown()):
            ok, _size, msg = dw._curl_download("http://x", dest, 0, None, registry=reg)
        self.assertFalse(ok)
        self.assertIn("已取消", msg)
        self.assertFalse(holder[0].alive)
        self.assertEqual(holder[0].pid, 777)

    def test_hf_pull_关闭后不探测不下载且运行时传登记表(self):
        reg = ProcessRegistry()
        reg.shutdown()
        with mock.patch.object(dw, "hf_sources",
                               return_value=[("ModelScope", "http://x")]), \
             mock.patch.object(dw, "_probe_total") as probe:
            ok, _size, msg = dw.hf_pull("r", "p", "dest.bin", expect=10, registry=reg)
        self.assertFalse(ok)
        self.assertIn("已取消", msg)
        probe.assert_not_called()

        reg2 = FakeRegistry()
        with mock.patch.object(dw, "hf_sources",
                               return_value=[("ModelScope", "http://x")]), \
             mock.patch.object(dw, "proxy_for", return_value=""), \
             mock.patch.object(dw, "_probe_total", return_value=5), \
             mock.patch.object(dw, "_curl_download",
                               return_value=(True, 5, "完成")) as curl:
            ok, _size, _msg = dw.hf_pull("r", "p", "dest.bin", expect=5, registry=reg2)
        self.assertTrue(ok)
        self.assertIs(curl.call_args.kwargs["registry"], reg2)


if __name__ == "__main__":
    unittest.main()