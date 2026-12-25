# -*- coding: utf-8 -*-
"""发版工具的在线更新清单生成与 app-releases 发布单测。"""
import base64
import json
import os
import sys
import tempfile
import types
import unittest
import zipfile
from unittest import mock

LAUNCHER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, LAUNCHER)

import 发版 as rel  # noqa: E402
import 在线更新 as up  # noqa: E402


class TestMakeUpdateBundle(unittest.TestCase):
    def test_生成单文件更新zip与清单(self):
        with tempfile.TemporaryDirectory() as d:
            exe = os.path.join(d, rel.EXE_NAME)
            with open(exe, "wb") as fh:
                fh.write(b"MZ-fake-exe")
            args = types.SimpleNamespace(
                launcher="v1.13.0", version="v1.17.0", notes="在线更新试运行",
                min_version="1.13.0")
            with mock.patch.object(rel, "DIST", d):
                uz, mp, data = rel.make_update_bundle(
                    args, exe, "Simiely/video-upscale-deploy")
            self.assertTrue(os.path.isfile(uz))
            self.assertTrue(os.path.isfile(mp))
            with zipfile.ZipFile(uz) as z:
                self.assertEqual(z.namelist(), [rel.EXE_NAME])
            with open(mp, encoding="utf-8") as fh:
                loaded = json.load(fh)
            self.assertEqual(loaded["schema"], 2)
            self.assertEqual(loaded["app"], "video-launcher")
            self.assertEqual(loaded["version"], "1.13.0")
            self.assertEqual(loaded["min_version"], "1.13.0")
            self.assertEqual(loaded["notes"], "在线更新试运行")
            url = loaded["platforms"][up.PLATFORM]["url"]
            self.assertEqual(url, "https://github.com/Simiely/video-upscale-deploy/"
                                  "releases/download/v1.17.0/ComfyUI-Launcher-v1.13.0.zip")
            self.assertEqual(loaded["platforms"][up.PLATFORM]["sha256"], up.sha256_file(uz))
            self.assertTrue(loaded["platforms"][up.PLATFORM]["mirrors"])
            self.assertEqual(data, loaded)

    def test_notes默认取CHANGELOG摘要(self):
        args = types.SimpleNamespace(launcher="v1.13.0", notes="")
        with mock.patch.object(rel, "changelog_section", return_value="## v1.13.0\n**新增** 在线更新"):
            text = rel._manifest_notes(args)
        self.assertIn("新增", text)
        self.assertNotIn("#", text)


class TestPublishManifest(unittest.TestCase):
    def _write(self, d):
        p = os.path.join(d, "latest.json")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write('{"schema":2}')
        return p

    def test_dry_run不调用api(self):
        args = types.SimpleNamespace(dry_run=True, launcher="v1.13.0")
        with tempfile.TemporaryDirectory() as d, mock.patch.object(rel, "api") as api:
            rel.publish_manifest(args, self._write(d), "Simiely/video-upscale-deploy")
        api.assert_not_called()

    def test_已存在清单时带sha更新(self):
        calls = []

        def fake_api(method, path, body=None, raw=None, host="api.github.com",
                     tries=4, allow_404=False):
            calls.append((method, path, body, allow_404))
            if method == "GET":
                return {"sha": "old-sha"}
            return {"commit": {"sha": "new-commit-sha"}}

        args = types.SimpleNamespace(dry_run=False, launcher="v1.13.0")
        with tempfile.TemporaryDirectory() as d, mock.patch.object(rel, "api", side_effect=fake_api):
            rel.publish_manifest(args, self._write(d), "Simiely/video-upscale-deploy")
        self.assertEqual(calls[0][0], "GET")
        self.assertEqual(calls[0][1], "/repos/Simiely/app-releases/contents/video-launcher/latest.json")
        self.assertTrue(calls[0][3])                  # allow_404
        put = calls[1]
        self.assertEqual(put[0], "PUT")
        self.assertEqual(put[2]["sha"], "old-sha")
        self.assertEqual(put[2]["branch"], "main")
        self.assertIn("v1.13.0", put[2]["message"])
        self.assertEqual(base64.b64decode(put[2]["content"]).decode("utf-8"), '{"schema":2}')

    def test_清单不存在时创建且失败明确报错(self):
        def fake_api(method, path, body=None, raw=None, host="api.github.com",
                     tries=4, allow_404=False):
            if method == "GET":
                return None
            raise SystemExit("HTTP 403 forbidden")

        args = types.SimpleNamespace(dry_run=False, launcher="v1.13.0")
        with tempfile.TemporaryDirectory() as d, mock.patch.object(rel, "api", side_effect=fake_api):
            with self.assertRaises(SystemExit) as err:
                rel.publish_manifest(args, self._write(d), "Simiely/video-upscale-deploy")
        self.assertIn("Release 资产已上传", str(err.exception))
        self.assertIn("--manifest-only", str(err.exception))


if __name__ == "__main__":
    unittest.main()