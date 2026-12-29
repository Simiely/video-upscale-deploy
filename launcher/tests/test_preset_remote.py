# -*- coding: utf-8 -*-
"""云端预设同步：清单校验、按需下载、哈希校验、用户文件保护与本地降级。"""
import hashlib
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

LAUNCHER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(LAUNCHER)
sys.path.insert(0, LAUNCHER)

import 部署下载 as dw  # noqa: E402
import 部署资源 as dr  # noqa: E402
import 预设同步 as ps  # noqa: E402


def ui_bytes(tag):
    return json.dumps({"nodes": [{"id": tag}], "links": []},
                      ensure_ascii=False).encode("utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def entry(path, data):
    return {"path": path, "sha256": sha(data), "size": len(data)}


class TestPresetIndex(unittest.TestCase):
    def test_仓库清单与真实UI工作流一致(self):
        index_path = os.path.join(REPO, "workflows", "preset-index.json")
        with open(index_path, encoding="utf-8") as fh:
            index = json.load(fh)
        entries = ps.parse_index(index)
        expected = []
        wf = os.path.join(REPO, "workflows")
        for dirpath, dirnames, filenames in os.walk(wf):
            dirnames[:] = sorted(d for d in dirnames if d not in dr.SKIP_WORKFLOW_DIRS)
            for fn in sorted(filenames):
                if not fn.lower().endswith(".json") or fn == "preset-index.json":
                    continue
                path = os.path.join(dirpath, fn)
                if not dr._is_ui_workflow(path):
                    continue
                with open(path, "rb") as fh:
                    data = fh.read()
                rel = os.path.relpath(path, REPO).replace(os.sep, "/")
                expected.append({"path": rel, "sha256": sha(data), "size": len(data)})
        expected.sort(key=lambda x: x["path"])
        self.assertEqual(index["version"], 1)
        self.assertEqual(entries, expected)
        self.assertGreaterEqual(len(entries), 24)
        self.assertIn("workflows/FlashVSR-放大2x-提速-有声.json",
                      [e["path"] for e in entries])
        self.assertIn("workflows/SeedVR2-放大2160p-4K极致.json",
                      [e["path"] for e in entries])

    def test_清单非法条目被拒(self):
        good = {"version": 1, "files": [{"path": "workflows/SeedVR2-a.json",
                                        "sha256": "a" * 64, "size": 12}]}
        self.assertEqual(len(ps.parse_index(good)), 1)
        bad_cases = [
            {"version": 2, "files": good["files"]},
            {"version": 1, "files": []},
            {"version": 1, "files": [{"path": "../evil.json", "sha256": "a" * 64}]},
            {"version": 1, "files": [{"path": "workflows/SeedVR2-画布原件/a.json",
                                      "sha256": "a" * 64}]},
            {"version": 1, "files": [{"path": "workflows/a.json", "sha256": "xyz"}]},
            {"version": 1, "files": [{"path": "workflows/a.txt", "sha256": "a" * 64}]},
            {"version": 1, "files": [{"path": "workflows/a.json", "sha256": "a" * 64},
                                     {"path": "workflows/a.json", "sha256": "a" * 64}]},
        ]
        for data in bad_cases:
            with self.assertRaises(ps.PresetSyncError):
                ps.parse_index(data)


class TestDownload(unittest.TestCase):
    def test_哈希错误时尝试下一个地址(self):
        data = ui_bytes(1)
        with mock.patch.object(ps, "file_urls",
                               return_value=["https://a.example/x", "https://b.example/x"]), \
             mock.patch.object(ps, "_read_url", side_effect=[b"bad", data]) as read:
            self.assertEqual(ps.download_file("workflows/SeedVR2-a.json", sha(data)), data)
        self.assertEqual(read.call_count, 2)

    def test_全部哈希错误则失败(self):
        data = ui_bytes(1)
        with mock.patch.object(ps, "file_urls", return_value=["https://a.example/x"]), \
             mock.patch.object(ps, "_read_url", return_value=b"bad"):
            with self.assertRaises(ps.PresetSyncError):
                ps.download_file("workflows/SeedVR2-a.json", sha(data))

    def test_不是UI工作流被拒(self):
        data = json.dumps({"1": {"class_type": "X"}}).encode("utf-8")
        with mock.patch.object(ps, "file_urls", return_value=["https://a.example/x"]), \
             mock.patch.object(ps, "_read_url", return_value=data):
            with self.assertRaises(ps.PresetSyncError):
                ps.download_file("workflows/SeedVR2-a.json", sha(data))


class TestApplyRemote(unittest.TestCase):
    def setUp(self):
        base = tempfile.mkdtemp()
        self.dep = os.path.join(base, "dep")
        os.makedirs(os.path.join(self.dep, "workflows"))
        self.comfy = os.path.join(base, "comfy")
        self.cfg = {"deploy_root": self.dep, "comfy_dir": self.comfy}
        self.dst = dr.ensure_workflow_dir(self.cfg)
        self.mpath = dr._manifest_path(self.cfg)

    def _write(self, rel, data):
        p = os.path.join(self.dst, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(data)
        return p

    def _read(self, rel):
        with open(os.path.join(self.dst, *rel.split("/")), "rb") as fh:
            return fh.read()

    def test_只下载新增与变更并保护用户文件(self):
        new_path = "workflows/SeedVR2-new.json"
        new_data = ui_bytes("new")
        change_path = "workflows/SeedVR2-change.json"
        old_change, new_change = ui_bytes("old"), ui_bytes("new-change")
        self._write("SeedVR2/SeedVR2-change.json", old_change)

        self._write("FlashVSR/FlashVSR-user.json", ui_bytes("user"))
        self._write("Kandinsky/Kandinsky-modified.json", ui_bytes("user-edit"))
        self._write("Z-Image/Z-Image-same.json", ui_bytes("same"))
        manifest = {
            "SeedVR2/SeedVR2-change.json": sha(old_change),
            "Kandinsky/Kandinsky-modified.json": sha(ui_bytes("old-template")),
            "Wan2.2/Wan2.2-deleted.json": sha(ui_bytes("old-deleted")),
            "Z-Image/Z-Image-same.json": sha(ui_bytes("same")),
        }
        dr._save_manifest_state(self.mpath, manifest,
                               {"SeedVR2/SeedVR2-change.json": "local"})
        entries = [
            entry(new_path, new_data),
            entry(change_path, new_change),
            entry("workflows/FlashVSR-user.json", ui_bytes("remote-user")),
            entry("workflows/Kandinsky/Kandinsky-modified.json", ui_bytes("remote-modified")),
            entry("workflows/Wan2.2/Wan2.2-deleted.json", ui_bytes("remote-deleted")),
            entry("workflows/ZImage/Z-Image-same.json", ui_bytes("same")),
        ]
        calls = []

        def fake_download(path, digest):
            calls.append((path, digest))
            return {new_path: new_data, change_path: new_change}[path]

        added, updated, skipped, downloaded, _msg = ps.apply_remote_entries(
            self.cfg, entries, fake_download)
        self.assertEqual((added, updated, skipped, downloaded), (1, 1, 4, 2))
        self.assertEqual([c[0] for c in calls], sorted([new_path, change_path]))
        self.assertEqual(self._read("SeedVR2/SeedVR2-new.json"), new_data)
        self.assertEqual(self._read("SeedVR2/SeedVR2-change.json"), new_change)
        self.assertEqual(self._read("FlashVSR/FlashVSR-user.json"), ui_bytes("user"))
        self.assertEqual(self._read("Kandinsky/Kandinsky-modified.json"),
                         ui_bytes("user-edit"))
        self.assertFalse(os.path.exists(
            os.path.join(self.dst, "Wan2.2", "Wan2.2-deleted.json")))
        self.assertEqual(self._read("Z-Image/Z-Image-same.json"), ui_bytes("same"))
        files, sources = dr._load_manifest_state(self.mpath)
        self.assertEqual(files["SeedVR2/SeedVR2-new.json"], sha(new_data))
        self.assertEqual(files["SeedVR2/SeedVR2-change.json"], sha(new_change))
        self.assertEqual(sources["SeedVR2/SeedVR2-new.json"], "remote")
        self.assertEqual(sources["SeedVR2/SeedVR2-change.json"], "remote")

        def boom(_path, _digest):
            raise AssertionError("无变更时不应下载")

        added2, updated2, skipped2, downloaded2, _ = ps.apply_remote_entries(
            self.cfg, entries, boom)
        self.assertEqual((added2, updated2, downloaded2), (0, 0, 0))
        self.assertEqual(skipped2, 6)

    def test_本地旧内置不会把云端更新降级(self):
        local_data = ui_bytes("local")
        remote_data = ui_bytes("remote")
        src = os.path.join(self.dep, "workflows", "SeedVR2-local.json")
        with open(src, "wb") as fh:
            fh.write(local_data)
        self.assertEqual(dw.auto_sync_workflows(self.cfg)[:2], (1, 0))
        target_rel = "SeedVR2/SeedVR2-local.json"
        self.assertEqual(self._read(target_rel), local_data)

        ps.apply_remote_entries(
            self.cfg, [entry("workflows/SeedVR2-local.json", remote_data)],
            lambda _p, _s: remote_data)
        self.assertEqual(self._read(target_rel), remote_data)
        _files, sources = dr._load_manifest_state(self.mpath)
        self.assertEqual(sources[target_rel], "remote")

        self.assertEqual(dw.auto_sync_workflows(self.cfg)[:2], (0, 0))
        self.assertEqual(self._read(target_rel), remote_data)

    def test_按显存档位只同步对应LTX预设(self):
        s12 = ui_bytes("12g")
        s16 = ui_bytes("16g")
        entries = [
            entry("workflows/LTX-2.5/12G/LTX-2.5-T2V.json", s12),
            entry("workflows/LTX-2.5/16G/LTX-2.5-T2V.json", s16),
        ]
        cfg12 = dict(self.cfg, vram_profile="12g")
        added, _u, _s, _d, _m = ps.apply_remote_entries(
            cfg12, entries, lambda p, _s: s12 if "/12G/" in p else s16)
        self.assertEqual(added, 1)
        self.assertEqual(self._read("LTX-2.5/LTX-2.5-T2V.json"), s12)
        self.assertFalse(os.path.exists(
            os.path.join(self.dst, "LTX-2.5", "12G")))


if __name__ == "__main__":
    unittest.main()