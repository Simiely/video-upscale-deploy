# -*- coding: utf-8 -*-
"""App.on_close 单测：确认顺序、取消退出不产生副作用、心跳标志不被提前置位。"""
import os
import sys
import unittest
from unittest import mock

LAUNCHER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, LAUNCHER)

import 视频方案启动器 as main_mod  # noqa: E402


class FakeService:
    def __init__(self, own, events):
        self.own = own
        self.events = events

    def shutdown(self, close_service=True):
        self.events.append(("service_shutdown", close_service))


class FakeDeploy:
    def __init__(self, busy, events):
        self._busy = busy
        self.events = events

    def busy(self):
        self.events.append(("deploy_busy",))
        return self._busy

    def shutdown(self):
        self.events.append(("deploy_shutdown",))


class FakeJobs:
    def __init__(self, events):
        self.events = events

    def shutdown(self):
        self.events.append(("jobs_shutdown",))


class FakeUpdate:
    def __init__(self, busy, events):
        self._busy = busy
        self.events = events

    def busy(self):
        self.events.append(("update_busy",))
        return self._busy

    def shutdown(self):
        self.events.append(("update_shutdown",))


class FakeLogFile:
    def __init__(self, events):
        self.events = events

    def close(self):
        self.events.append(("log_close",))


class FakeRoot:
    def __init__(self, events):
        self.events = events

    def destroy(self):
        self.events.append(("destroy",))


def make_app(own=True, deploy_busy=True, events=None):
    events = events if events is not None else []
    app = main_mod.App.__new__(main_mod.App)
    app._closing = False
    app.service = FakeService(own, events)
    app.deploy = FakeDeploy(deploy_busy, events)
    app.jobs = FakeJobs(events)
    app.logfile = FakeLogFile(events)
    app.root = FakeRoot(events)
    return app, events


class TestAppClose(unittest.TestCase):
    def test_取消部署退出不关服务不置closed不销毁窗口(self):
        app, events = make_app(own=True, deploy_busy=True)
        answers = [True, False]
        closing_during_ask = []

        def ask(title, _msg):
            closing_during_ask.append((title, app._closing))
            return answers.pop(0)

        with mock.patch.object(main_mod.messagebox, "askyesno", side_effect=ask):
            app.on_close()
        # 弹窗期间 _closing 仍为 False，心跳在这段时间不会停排
        self.assertEqual(closing_during_ask, [("关闭服务", False), ("部署还在跑", False)])
        self.assertFalse(app._closing)
        self.assertEqual(events, [("deploy_busy",)])   # 无任何清理副作用

    def test_全部确认后按顺序清理再销毁(self):
        app, events = make_app(own=True, deploy_busy=True)
        with mock.patch.object(main_mod.messagebox, "askyesno", return_value=True):
            app.on_close()
        self.assertTrue(app._closing)
        self.assertEqual(events, [
            ("deploy_busy",),
            ("jobs_shutdown",),
            ("service_shutdown", True),
            ("deploy_shutdown",),
            ("log_close",),
            ("destroy",),
        ])

    def test_没有部署任务时不弹部署框且仍然禁止再拉起服务(self):
        app, events = make_app(own=False, deploy_busy=False)
        with mock.patch.object(main_mod.messagebox, "askyesno") as ask:
            app.on_close()
        ask.assert_not_called()
        self.assertTrue(app._closing)
        self.assertEqual(events, [
            ("deploy_busy",),
            ("jobs_shutdown",),
            ("service_shutdown", False),
            ("log_close",),
            ("destroy",),
        ])

    def test_更新下载中退出需确认并关闭控制器(self):
        app, events = make_app(own=False, deploy_busy=False)
        app.update = FakeUpdate(True, events)
        with mock.patch.object(main_mod.messagebox, "askyesno", return_value=False) as ask:
            app.on_close()
        self.assertEqual(ask.call_args[0][0], "更新还在进行")
        self.assertFalse(app._closing)
        self.assertEqual(events, [("deploy_busy",), ("update_busy",)])

        app2, events2 = make_app(own=False, deploy_busy=False)
        app2.update = FakeUpdate(True, events2)
        with mock.patch.object(main_mod.messagebox, "askyesno", return_value=True):
            app2.on_close()
        self.assertEqual(events2, [
            ("deploy_busy",),
            ("update_busy",),
            ("jobs_shutdown",),
            ("update_shutdown",),
            ("service_shutdown", False),
            ("log_close",),
            ("destroy",),
        ])


if __name__ == "__main__":
    unittest.main()