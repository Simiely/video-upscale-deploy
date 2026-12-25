# -*- coding: utf-8 -*-
"""在线更新纯逻辑单测：清单、版本、下载校验、zip 安全、替换脚本。"""
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import 在线更新 as up  # noqa: E402


class FakeResp:
    def __init__(self, chunks, headers=None):
        self._chunks = list(chunks)
        self.headers = headers or {}

    def read(self, _n=-1):
        return self._chunks.pop(0) if self._chunks else b""

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def valid_manifest(**over):
    data = {
        "schema": 2,
        "app": "video-launcher",
        "channel": "stable",
        "version": "1.13.0",
        "min_version": "1.13.0",
        "rollout": 100,
        "revoked": [],
        "notes": "test",
        "pub_date": "2026-12-25T00:00:00Z",
        "platforms": {
            "windows-x86_64": {
                "variant": "onefile-zip",
                "url": "https://github.com/Simiely/video-upscale-deploy/releases/download/v1.17.0/x.zip",
                "size": 123,
                "sha256": "a" * 64,
                "mirrors": ["https://ghproxy.net/" + "https://github.com/x/y.zip", "http://bad"],
            }
        },
    }
    data.update(over)
    return data


class TestVersion(unittest.TestCase):
    def test_normalize_and_compare(self):
        self.assertEqual(up.normalize_version("v1.13.0"), "1.13.0")
        self.assertTrue(up.is_newer("1.13.1", "1.13.0"))
        self.assertTrue(up.is_newer("1.14", "1.13.9"))
        self.assertFalse(up.is_newer("1.13", "1.13.0"))
        self.assertFalse(up.is_newer("1.12.9", "1.13.0"))
        with self.assertRaises(up.UpdateError):
            up.normalize_version("1.13.0-beta")
        with self.assertRaises(up.UpdateError):
            up.normalize_version("1.13..0")


class TestManifest(unittest.TestCase):
    def test_schema2_valid_and_mirrors_filtered(self):
        info = up.parse_manifest(valid_manifest())
        self.assertEqual(info["version"], "1.13.0")
        self.assertEqual(info["app"], "video-launcher")
        self.assertEqual(info["size"], 123)
        self.assertEqual(len(info["mirrors"]), 1)      # http 镜像被丢弃
        self.assertTrue(info["mirrors"][0].startswith("https://"))

    def test_bad_fields_rejected(self):
        bads = [
            valid_manifest(app="other-app"),
            valid_manifest(schema=99),
            valid_manifest(channel="beta"),
            valid_manifest(version="1.13.0-beta"),
            valid_manifest(revoked=["1.13.0"]),
            valid_manifest(rollout=101),
        ]
        for bad in bads:
            with self.assertRaises(up.UpdateError):
                up.parse_manifest(bad)
        for mut in (
            lambda m: m["platforms"]["windows-x86_64"].update(url="http://insecure/x.zip"),
            lambda m: m["platforms"]["windows-x86_64"].pop("sha256"),
            lambda m: m["platforms"]["windows-x86_64"].update(size=up.MAX_PACKAGE_BYTES + 1),
            lambda m: m.pop("platforms"),
        ):
            m = valid_manifest()
            mut(m)
            with self.assertRaises(up.UpdateError):
                up.parse_manifest(m)

    def test_assets_fallback(self):
        m = valid_manifest()
        m.pop("platforms")
        m["assets"] = [{
            "platform": "windows-x86_64",
            "url": "https://example.com/a.zip",
            "size": 5,
            "sha256": "b" * 64,
        }]
        info = up.parse_manifest(m)
        self.assertEqual(info["url"], "https://example.com/a.zip")

    def test_fetch_manifest_falls_back_to_mirror(self):
        calls = []
        body = json.dumps(valid_manifest()).encode("utf-8")

        def fake_request(url, timeout=15, proxy=""):
            calls.append(url)
            if len(calls) == 1:
                raise OSError("raw blocked")
            return FakeResp([body])

        with mock.patch.object(up, "_request", side_effect=fake_request):
            info = up.fetch_manifest(["https://raw.example/a.json",
                                      "https://mirror.example/a.json"])
        self.assertEqual(info["version"], "1.13.0")
        self.assertEqual(len(calls), 2)
        self.assertIn("t=", calls[0])

    def test_manifest_urls_require_https(self):
        with self.assertRaises(up.UpdateError):
            up.manifest_urls("http://example.com/latest.json")

    def test_rollout_stable(self):
        self.assertTrue(up.in_rollout("1.13.0", 100))
        self.assertFalse(up.in_rollout("1.13.0", 0))
        a = [up.in_rollout("1.13.0", 37, "seed-x") for _ in range(3)]
        self.assertEqual(len(set(a)), 1)

    def test_make_manifest_roundtrip(self):
        d = tempfile.mkdtemp()
        z = os.path.join(d, "ComfyUI-Launcher-v1.13.0.zip")
        with open(z, "wb") as fh:
            fh.write(b"fake-zip")
        data = up.make_manifest(
            "v1.13.0", z,
            "https://github.com/Simiely/video-upscale-deploy/releases/download/v1.17.0/x.zip",
            notes="notes", min_version="1.13.0")
        self.assertEqual(data["schema"], 2)
        self.assertEqual(data["app"], "video-launcher")
        self.assertEqual(data["version"], "1.13.0")
        self.assertEqual(data["platforms"]["windows-x86_64"]["size"], 8)
        self.assertEqual(data["platforms"]["windows-x86_64"]["sha256"],
                         hashlib.sha256(b"fake-zip").hexdigest())
        self.assertEqual(len(data["platforms"]["windows-x86_64"]["mirrors"]), 3)
        info = up.parse_manifest(up.manifest_text(data))
        self.assertEqual(info["url"], data["platforms"]["windows-x86_64"]["url"])


class TestDownload(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.dest = os.path.join(self.tmp, "update.zip")
        self.data = b"hello update package"
        self.info = {
            "url": "https://a.example/pkg.zip",
            "mirrors": ["https://b.example/pkg.zip"],
            "size": len(self.data),
            "sha256": hashlib.sha256(self.data).hexdigest(),
        }

    def test_download_ok_and_progress(self):
        seen = []
        with mock.patch.object(up, "_request", return_value=FakeResp([self.data[:5], self.data[5:]])):
            path, size, sha = up.download_package(
                self.info, self.dest,
                progress=lambda c, t: seen.append((c, t)))
        self.assertEqual(size, len(self.data))
        self.assertEqual(sha, self.info["sha256"])
        self.assertEqual(seen[-1], (len(self.data), len(self.data)))
        self.assertTrue(os.path.isfile(path))

    def test_download_bad_hash_falls_back_mirror(self):
        calls = []

        def fake_request(url, timeout=30, proxy=""):
            calls.append(url)
            payload = b"corrupted bytes" if len(calls) == 1 else self.data
            return FakeResp([payload])

        with mock.patch.object(up, "_request", side_effect=fake_request):
            _, size, sha = up.download_package(self.info, self.dest)
        self.assertEqual(size, len(self.data))
        self.assertEqual(sha, self.info["sha256"])
        self.assertEqual(len(calls), 2)
        self.assertTrue(calls[1].startswith("https://b.example/"))

    def test_download_cancel(self):
        with mock.patch.object(up, "_request", return_value=FakeResp([self.data])):
            with self.assertRaises(up.UpdateCancelled):
                up.download_package(self.info, self.dest, cancelled=lambda: True)
        self.assertFalse(os.path.exists(self.dest))

    def test_download_size_mismatch_rejected(self):
        info = dict(self.info, size=len(self.data) + 1)
        with mock.patch.object(up, "_request", return_value=FakeResp([self.data])) as _req:
            with self.assertRaises(up.UpdateError):
                up.download_package(info, self.dest)
        self.assertFalse(os.path.exists(self.dest))


class TestZipAndStaging(unittest.TestCase):
    def _zip(self, entries):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "pkg.zip")
        with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
            for name, data in entries.items():
                z.writestr(name, data)
        return p

    def test_extract_zip_slip_rejected(self):
        p = self._zip({"../evil.txt": "x"})
        with self.assertRaises(up.UpdateError):
            up.extract_zip(p, tempfile.mkdtemp())
        p = self._zip({"C:/evil.txt": "x"})
        with self.assertRaises(up.UpdateError):
            up.extract_zip(p, tempfile.mkdtemp())

    def test_prepare_staging_root_and_nested(self):
        work = tempfile.mkdtemp()
        p = self._zip({up.EXE_NAME: b"exe-bytes"})
        exe = up.prepare_staging(p, work)
        self.assertEqual(os.path.basename(exe), up.EXE_NAME)
        with open(exe, "rb") as fh:
            self.assertEqual(fh.read(), b"exe-bytes")
        self.assertFalse(os.path.exists(os.path.join(work, "extract")))

        work2 = tempfile.mkdtemp()
        p2 = self._zip({"launcher/" + up.EXE_NAME: b"exe-2"})
        exe2 = up.prepare_staging(p2, work2)
        with open(exe2, "rb") as fh:
            self.assertEqual(fh.read(), b"exe-2")

    def test_prepare_staging_missing_exe(self):
        p = self._zip({"readme.txt": "no exe"})
        with self.assertRaises(up.UpdateError):
            up.prepare_staging(p, tempfile.mkdtemp())

    def test_ensure_update_dir_and_unwritable(self):
        d = tempfile.mkdtemp()
        self.assertEqual(up.ensure_update_dir(d), os.path.join(d, "update"))
        with mock.patch("os.makedirs", side_effect=PermissionError("denied")):
            with self.assertRaises(up.UpdateError):
                up.ensure_update_dir(d)


class TestApplyScript(unittest.TestCase):
    def test_script_contract(self):
        text = up.build_apply_script(r"C:\App", r"C:\App\update\staging", 1234, "1.13.0")
        self.assertIn("Local\\ComfyUILauncher.UpdateApply", text)
        self.assertIn("$OldPid = 1234", text)
        self.assertIn("$ExeName = 'ComfyUI启动器.exe'", text)
        self.assertIn("Rename-Item -LiteralPath $Exe -NewName ($ExeName + '.old')", text)
        self.assertIn("Start-Sleep -Milliseconds 1500", text)
        self.assertIn("Undo-Update", text)
        self.assertNotIn("_internal", text)       # 单文件 exe 不碰 _internal

    def test_apply_writes_bom_crlf_and_uses_no_window(self):
        d = tempfile.mkdtemp()
        staging = os.path.join(d, "update", "staging")
        os.makedirs(staging)
        with mock.patch.object(up.subprocess, "Popen") as popen:
            script = up.apply(d, staging, 999, "1.13.0")
        with open(script, "rb") as fh:
            raw = fh.read()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertIn(b"\r\n", raw)
        cmd = popen.call_args[0][0]
        self.assertIn("-File", cmd)
        self.assertEqual(popen.call_args[1]["creationflags"],
                         getattr(up.subprocess, "CREATE_NO_WINDOW", 0))
        self.assertNotIn("DETACHED_PROCESS", str(cmd))

    def test_apply_strips_pyinstaller_env_for_new_exe(self):
        """frozen 启动器拉起替换脚本前必须剥离 _PYI*，否则新 exe 启动即退。"""
        d = tempfile.mkdtemp()
        staging = os.path.join(d, "update", "staging")
        os.makedirs(staging)
        fake = {"_PYI_ARCHIVE_FILE": "C:\\App\\old.exe",
                "_PYI_APPLICATION_HOME_DIR": "C:\\Temp\\_MEI123",
                "_PYI_PARENT_PROCESS_LEVEL": "1",
                "_MEIPASS2": "C:\\Temp\\_MEI123",
                "PATH": os.environ.get("PATH", ""),
                "KEEP_ME": "1"}
        with mock.patch.dict(up.os.environ, fake, clear=True):
            with mock.patch.object(up.subprocess, "Popen") as popen:
                up.apply(d, staging, 999, "1.13.0")
        env = popen.call_args[1]["env"]
        for key in ("_PYI_ARCHIVE_FILE", "_PYI_APPLICATION_HOME_DIR",
                    "_PYI_PARENT_PROCESS_LEVEL", "_MEIPASS2"):
            self.assertNotIn(key, env)
        self.assertEqual(env.get("KEEP_ME"), "1")
        self.assertEqual(env.get("PATH"), fake["PATH"])

    def test_running_from_install_false_in_source(self):
        self.assertFalse(up.running_from_install())


if __name__ == "__main__":
    unittest.main()