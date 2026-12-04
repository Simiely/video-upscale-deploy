# -*- coding: utf-8 -*-
"""发版工具的两条硬要求：资产哈希可核、TLS 证书必须校验。"""
import hashlib
import os
import ssl
import sys
import tempfile
import unittest
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import 发版 as rel  # noqa: E402


class TestHash(unittest.TestCase):
    def test_sha256_file(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "a.bin")
        with open(p, "wb") as fh:
            fh.write(b"abc")
        self.assertEqual(rel.sha256_file(p), hashlib.sha256(b"abc").hexdigest())

    def test_sha256sums_是GNU格式(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "包.zip")
        with open(p, "wb") as fh:
            fh.write(b"x")
        out = rel.write_sha256sums(d, (p,))
        with open(out, encoding="utf-8") as fh:
            line = fh.read().strip()
        h, name = line.split("  ", 1)
        self.assertEqual(len(h), 64)
        self.assertEqual(name, "包.zip")


class TestTls(unittest.TestCase):
    def test_默认上下文校验证书(self):
        handlers = rel._opener().handlers
        ctx = next(h._context for h in handlers
                   if isinstance(h, urllib.request.HTTPSHandler))
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(ctx.check_hostname)


if __name__ == "__main__":
    unittest.main()
