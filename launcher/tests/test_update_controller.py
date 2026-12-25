# -*- coding: utf-8 -*-
"""UpdateController 单测：事件路由、版本门槛、取消与替换入口。"""
import os
import queue
import sys
import tempfile
import unittest
from unittest import mock

LAUNCHER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, LAUNCHER)

import 在线更新 as up  # noqa: E402
from controllers.update import UpdateController, JOB_CHECK, JOB_DOWNLOAD  # noqa: E402


class ImmediateJobs:
    def __init__(self):
        self.busy_names = set()
        self.closed = False

    def submit(self, name, fn, *, on_done=None, on_error=None):
        if self.closed or name in self.busy_names:
            return False
        self.busy_names.add(name)
        try:
            res = fn()
            if on_done:
                on_done(res)
        except Exception as exc:
            if on_error:
                on_error(exc, "tb")
        finally:
            self.busy_names.discard(name)
        return True

    def is_busy(self, name):
        return name in self.busy_names

    def shutdown(self):
        self.closed = True


def make_manifest(version="1.13.1", min_version="1.13.0"):
    return {
        "schema": 2, "app": "video-launcher", "channel": "stable",
        "version": version, "min_version": min_version, "rollout": 100,
        "revoked": [], "notes": "修复若干问题", "pub_date": "2026-12-25T10:00:00Z",
        "released_at": "2026-12-25", "variant": "onefile-zip",
        "url": "https://github.com/Simiely/video-upscale-deploy/releases/download/v1.17.0/x.zip",
        "size": 1234, "sha256": "a" * 64, "mirrors": [], "source_url": "https://raw.example/latest.json",
    }


def make_controller(app_version="1.13.0", installed=True, app_dir=None):
    events, logs = [], []
    ctrl = UpdateController(
        {}, log=lambda msg, tag=None: logs.append((msg, tag)),
        post=lambda fn: fn(), jobs=ImmediateJobs(), closing=lambda: False,
        app_version=app_version, on_event=lambda kind, payload=None: events.append((kind, payload)),
        app_dir=app_dir or tempfile.mkdtemp(), installed=installed)
    return ctrl, events, logs


class TestCheck(unittest.TestCase):
    def test_发现新版并保留说明大小(self):
        ctrl, events, logs = make_controller()
        with mock.patch.object(up, "fetch_manifest", return_value=make_manifest()):
            self.assertTrue(ctrl.check(manual=True))
        kinds = [k for k, _p in events]
        self.assertIn("checking", kinds)
        self.assertIn("available", kinds)
        payload = dict(events)["available"]
        self.assertEqual(payload["version"], "1.13.1")
        self.assertEqual(payload["size"], 1234)
        self.assertTrue(ctrl.has_update())
        self.assertTrue(any("发现新版本 v1.13.1" in m for m, _t in logs))

    def test_已是最新(self):
        ctrl, events, _logs = make_controller(app_version="1.13.1")
        with mock.patch.object(up, "fetch_manifest", return_value=make_manifest()):
            self.assertTrue(ctrl.check(manual=True))
        payloads = dict(events)
        self.assertIn("latest", payloads)
        self.assertTrue(payloads["latest"]["manual"])
        self.assertFalse(ctrl.has_update())

    def test_版本低于min_version提示手动下载(self):
        ctrl, events, _logs = make_controller(app_version="1.12.0")
        with mock.patch.object(up, "fetch_manifest", return_value=make_manifest()):
            ctrl.check(manual=True)
        self.assertIn("manual_required", dict(events))
        self.assertFalse(ctrl.has_update())

    def test_灰度未命中按最新处理(self):
        ctrl, events, logs = make_controller()
        info = make_manifest()
        info["rollout"] = 0
        with mock.patch.object(up, "fetch_manifest", return_value=info):
            ctrl.check(manual=True)
        payload = dict(events)["latest"]
        self.assertTrue(payload["rollout_skipped"])
        self.assertFalse(ctrl.has_update())
        self.assertTrue(any("未命中灰度" in m for m, _t in logs))

    def test_检查失败区分手动与静默(self):
        ctrl, events, _logs = make_controller()
        with mock.patch.object(up, "fetch_manifest", side_effect=up.UpdateError("network down")):
            ctrl.check(manual=True)
        err = dict(events)["error"]
        self.assertTrue(err["manual"])
        self.assertEqual(err["scope"], "check")
        self.assertIn("network down", err["message"])

        ctrl2, events2, _logs2 = make_controller()
        with mock.patch.object(up, "fetch_manifest", side_effect=up.UpdateError("down")):
            ctrl2.check(manual=False)
        self.assertFalse(dict(events2)["error"]["manual"])

    def test_源码运行仅手动提示(self):
        ctrl, events, _logs = make_controller(installed=False)
        self.assertFalse(ctrl.check(manual=False))
        self.assertEqual(events, [])
        self.assertFalse(ctrl.check(manual=True))
        self.assertIn("unsupported", dict(events))

    def test_环境变量清单地址被使用(self):
        ctrl, _events, _logs = make_controller()
        seen = {}

        def fake_fetch(urls, timeout=15, proxy=""):
            seen["urls"] = urls
            return make_manifest(version="1.13.0")

        with mock.patch.dict(os.environ, {"LAUNCHER_UPDATE_MANIFEST":
                                          "https://example.com/custom.json"}):
            with mock.patch.object(up, "fetch_manifest", side_effect=fake_fetch):
                ctrl.check(manual=True)
        self.assertEqual(seen["urls"], ["https://example.com/custom.json"])


class TestDownload(unittest.TestCase):
    def test_下载成功发出ready(self):
        work = tempfile.mkdtemp()
        ctrl, events, logs = make_controller(app_dir=work)
        ctrl.info = make_manifest()
        ctrl._last_result = {"status": "available", "info": ctrl.info}

        def fake_download(info, dest, **kw):
            with open(dest, "wb") as fh:
                fh.write(b"zip")
            kw["progress"](len(b"zip"), len(b"zip"))
            return dest, 3, info["sha256"]

        staging_exe = os.path.join(work, "update", "staging", up.EXE_NAME)

        def fake_prepare(zip_path, workdir):
            os.makedirs(os.path.dirname(staging_exe), exist_ok=True)
            with open(staging_exe, "wb") as fh:
                fh.write(b"exe")
            return staging_exe

        with mock.patch.object(up, "download_package", side_effect=fake_download), \
             mock.patch.object(up, "prepare_staging", side_effect=fake_prepare):
            self.assertTrue(ctrl.start_download())
        kinds = [k for k, _p in events]
        self.assertIn("downloading", kinds)
        self.assertIn("progress", kinds)
        self.assertIn("ready", kinds)
        ready = dict(events)["ready"]
        self.assertEqual(ready["version"], "1.13.1")
        self.assertEqual(ready["staging"], os.path.dirname(staging_exe))
        self.assertTrue(any("已下载并校验" in m for m, _t in logs))

    def test_取消下载清理并发出cancelled(self):
        work = tempfile.mkdtemp()
        ctrl, events, _logs = make_controller(app_dir=work)
        ctrl.info = make_manifest()
        ctrl._last_result = {"status": "available", "info": ctrl.info}
        os.makedirs(os.path.join(work, "update"), exist_ok=True)
        with open(os.path.join(work, "update", "update.zip"), "wb") as fh:
            fh.write(b"partial")

        def fake_download(info, dest, **kw):
            raise up.UpdateCancelled("已取消下载")

        with mock.patch.object(up, "download_package", side_effect=fake_download):
            ctrl.start_download()
        self.assertIn("cancelled", dict(events))
        self.assertFalse(os.path.exists(os.path.join(work, "update", "update.zip")))

    def test_下载失败发出error且保留重试信息(self):
        ctrl, events, _logs = make_controller()
        ctrl.info = make_manifest()
        ctrl._last_result = {"status": "available", "info": ctrl.info}
        with mock.patch.object(up, "download_package", side_effect=up.UpdateError("sha256 校验失败")):
            ctrl.start_download()
        err = dict(events)["error"]
        self.assertEqual(err["scope"], "download")
        self.assertIn("sha256", err["message"])
        self.assertTrue(ctrl.has_update())        # 失败后可再次点更新重试

    def test_launch_apply走在线更新apply(self):
        work = tempfile.mkdtemp()
        ctrl, _events, _logs = make_controller(app_dir=work)
        staging = os.path.join(work, "update", "staging")
        with mock.patch.object(up, "apply", return_value="apply.ps1") as ap:
            got = ctrl.launch_apply(staging, "1.13.1")
        self.assertEqual(got, "apply.ps1")
        args = ap.call_args[0]
        self.assertEqual(args[0], work)
        self.assertEqual(args[1], staging)
        self.assertEqual(args[2], os.getpid())
        self.assertEqual(args[3], "1.13.1")

    def test_无更新信息不下载(self):
        ctrl, events, _logs = make_controller()
        self.assertFalse(ctrl.start_download())
        self.assertEqual(dict(events)["error"]["scope"], "download")

    def test_shutdown拒绝后续检查下载(self):
        ctrl, events, _logs = make_controller()
        ctrl.shutdown()
        self.assertFalse(ctrl.check(manual=True))
        self.assertFalse(ctrl.start_download())
        self.assertEqual(events, [])


if __name__ == "__main__":
    unittest.main()