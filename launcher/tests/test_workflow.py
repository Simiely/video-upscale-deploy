# -*- coding: utf-8 -*-
"""工作流图的取用与参数注入用例（纯逻辑，不起 ComfyUI）。

这里守的是"推送前改图"的三件事：认格式、换素材、按类名覆盖参数。
写错不会报错、只会在 ComfyUI 里静默用默认值，所以在本地就该钉死。
"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import 运行时 as rt  # noqa: E402


class TestGraphDetect(unittest.TestCase):
    def test_api格式(self):
        self.assertFalse(rt.is_ui_graph({"1": {"class_type": "KSampler", "inputs": {}}}))

    def test_ui格式(self):
        self.assertTrue(rt.is_ui_graph({"nodes": [{"id": 1}], "links": []}))

    def test_裹在api里的ui格式(self):
        self.assertTrue(rt.is_ui_graph({"api": {"nodes": [{"id": 1}]}}))

    def test_非dict(self):
        self.assertFalse(rt.is_ui_graph([]))
        self.assertFalse(rt.is_ui_graph(None))

    def test_节点计数(self):
        api = {"1": {}, "2": {}, "3": {}}
        self.assertEqual(rt.api_node_count(api), 3)
        self.assertEqual(rt.api_node_count({"nodes": [{}, {}]}), 2)
        self.assertEqual(rt.api_node_count({"api": {"nodes": [{}]}}), 1)
        self.assertEqual(rt.api_node_count(None), 0)


class TestApplyInput(unittest.TestCase):
    def test_两种载入节点都换(self):
        api = {
            "1": {"class_type": "VHS_LoadVideoPath", "inputs": {"video": "old.mp4"}},
            "2": {"class_type": "LoadVideoPath", "inputs": {"video": "old.mp4"}},
            "3": {"class_type": "KSampler", "inputs": {}},
        }
        n = rt.apply_input(api, "E:/in/new.mp4")
        self.assertEqual(n, 2)
        self.assertEqual(api["1"]["inputs"]["video"], "E:/in/new.mp4")
        self.assertEqual(api["2"]["inputs"]["video"], "E:/in/new.mp4")
        self.assertNotIn("video", api["3"]["inputs"])

    def test_空素材不动图(self):
        api = {"1": {"class_type": "VHS_LoadVideoPath", "inputs": {"video": "old.mp4"}}}
        self.assertEqual(rt.apply_input(api, ""), 0)
        self.assertEqual(api["1"]["inputs"]["video"], "old.mp4")

    def test_带引号的路径会剥掉(self):
        api = {"1": {"class_type": "LoadVideoPath", "inputs": {}}}
        rt.apply_input(api, '"E:/in/a b.mp4"')
        self.assertEqual(api["1"]["inputs"]["video"], "E:/in/a b.mp4")

    def test_长视频节点也换素材(self):
        api = {"1": {"class_type": "WBLongVideoUpscale", "inputs": {"video": "D:/old.mp4"}}}
        self.assertEqual(rt.apply_input(api, "E:/in/new.mp4"), 1)
        self.assertEqual(api["1"]["inputs"]["video"], "E:/in/new.mp4")


class TestApplyDefaults(unittest.TestCase):
    INFO = {"WBLongVideoUpscale": {"input": {"required": {
        "video": ["STRING", {"default": ""}],
        "keep_segments": ["BOOLEAN", {"default": True}],
        "images": ["IMAGE", {}]}}}}

    def test_补上缺失的默认值(self):
        api = {"1": {"class_type": "WBLongVideoUpscale", "inputs": {"video": "D:/a.mp4"}}}
        self.assertEqual(rt.apply_defaults(api, self.INFO), 1)
        self.assertTrue(api["1"]["inputs"]["keep_segments"])

    def test_不覆盖已有值且不补连线(self):
        api = {"1": {"class_type": "WBLongVideoUpscale",
                     "inputs": {"video": "x.mp4", "keep_segments": False}}}
        self.assertEqual(rt.apply_defaults(api, self.INFO), 0)
        self.assertFalse(api["1"]["inputs"]["keep_segments"])
        self.assertNotIn("images", api["1"]["inputs"])


class TestApplyPatch(unittest.TestCase):
    def test_按类名覆盖参数(self):
        api = {"1": {"class_type": "FlashVSRNode", "inputs": {"scale": 2}},
               "2": {"class_type": "Other", "inputs": {"scale": 2}}}
        self.assertEqual(rt.apply_patch(api, {"FlashVSRNode": {"scale": 4}}), 1)
        self.assertEqual(api["1"]["inputs"]["scale"], 4)
        self.assertEqual(api["2"]["inputs"]["scale"], 2)   # 别的节点不许误伤

    def test_空补丁(self):
        api = {"1": {"class_type": "X", "inputs": {}}}
        self.assertEqual(rt.apply_patch(api, {}), 0)
        self.assertEqual(rt.apply_patch(api, None), 0)


class TestApplyKeys(unittest.TestCase):
    def test_按键名覆盖并跳过连线(self):
        api = {"1": {"class_type": "FlashVSRNode",
                    "inputs": {"scale": 2, "link": ["2", 0]}},
               "2": {"class_type": "NoScale", "inputs": {"x": 1}}}
        self.assertEqual(rt.apply_keys(api, {"scale": 4, "link": 9}), 1)
        self.assertEqual(api["1"]["inputs"]["scale"], 4)
        self.assertEqual(api["1"]["inputs"]["link"], ["2", 0])   # 连线不动
        self.assertEqual(api["2"]["inputs"], {"x": 1})

    def test_跟随全部参数(self):
        api = {"1": {"class_type": "FlashVSRNode", "inputs": {"scale": 2}}}
        self.assertEqual(rt.apply_keys(api, {}), 0)
        self.assertEqual(api["1"]["inputs"]["scale"], 2)


class TestLoadVideoInput(unittest.TestCase):
    def test_原生LoadVideo只填文件名(self):
        api = {"1": {"class_type": "LoadVideo", "inputs": {"file": "old.mp4"}}}
        self.assertEqual(rt.apply_input(api, r"D:\clips\new.mp4", "new.mp4"), 1)
        self.assertEqual(api["1"]["inputs"]["file"], "new.mp4")

    def test_没给文件名时退回basename(self):
        api = {"1": {"class_type": "LoadVideo", "inputs": {}}}
        rt.apply_input(api, r"D:\clips\new.mp4")
        self.assertEqual(api["1"]["inputs"]["file"], "new.mp4")

    def test_stage_video放进input且可重入(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "a.mp4")
            with open(src, "wb") as f:
                f.write(b"x" * 8)
            cfg = {"comfy_dir": os.path.join(d, "comfy")}
            self.assertEqual(rt.stage_video(cfg, src), ("a.mp4", ""))
            self.assertTrue(os.path.isfile(
                os.path.join(cfg["comfy_dir"], "input", "a.mp4")))
            self.assertEqual(rt.stage_video(cfg, src), ("a.mp4", ""))   # 已就位不重复拷

    def test_stage_video素材不存在(self):
        name, err = rt.stage_video({"comfy_dir": "X"}, r"Z:\nope.mp4")
        self.assertIsNone(name)
        self.assertIn("素材不存在", err)


class TestSubgraph(unittest.TestCase):
    def test_UI图认得出子图实例(self):
        self.assertTrue(rt.has_subgraph(
            {"nodes": [{"type": "79dd8a95-ce9d-4c14-b264-2162e8bec5ce"}]}))

    def test_普通API图不误判(self):
        self.assertFalse(rt.has_subgraph(
            {"1": {"class_type": "LoadVideo", "inputs": {}}}))


class TestEngineFilter(unittest.TestCase):
    def _ctl(self):
        from controllers.workflow import WorkflowController
        return WorkflowController(
            {}, [{"id": "f1", "engine": "flashvsr", "name": "FlashVSR · 2x"},
                 {"id": "s1", "engine": "seedvr2", "name": "SeedVR2 · 1080p"}],
            config_path="", log=lambda *a, **k: None, jobs=None,
            comfy_alive=lambda: False)

    def test_按引擎过滤内置与扫描项(self):
        c = self._ctl()
        c.scanned = {"FlashVSR-放大2x.json": None, "SeedVR2-1080p.json": None,
                     "随手存.json": None}
        self.assertEqual(c.names("flashvsr"),
                         ["FlashVSR · 2x", "FlashVSR-放大2x.json", "随手存.json"])

    def test_手动加载的图不分引擎都可见(self):
        c = self._ctl()
        c.local = {"MiniMax-H3-I2V.json": {}}
        self.assertIn("MiniMax-H3-I2V.json", c.names("flashvsr"))


class TestPushGuards(unittest.TestCase):
    def _ctl(self):
        from controllers.workflow import WorkflowController
        c = WorkflowController({}, [], config_path="",
                               log=lambda *a, **k: None, jobs=None,
                               comfy_alive=lambda: False)
        c._object_info = lambda ttl=120: None   # 单测不碰真 ComfyUI
        return c

    def test_文生视频类没有素材节点也放行(self):
        api = {"1": {"class_type": "SaveVideo", "inputs": {"filename_prefix": "x"}}}
        got, why = self._ctl().api_for(api, None, r"D:\a.mp4", "k", "")
        self.assertIsNotNone(got, why)
        self.assertEqual(got["1"]["inputs"]["filename_prefix"], "x")

    def test_连保存节点都没有则拦下(self):
        api = {"1": {"class_type": "SomeNode", "inputs": {}}}
        got, why = self._ctl().api_for(api, None, r"D:\a.mp4", "k", "")
        self.assertIsNone(got)
        self.assertIn("没有保存节点", why)

    def test_output_node标注的第三方节点放行(self):
        c = self._ctl()
        c._object_info = lambda ttl=120: {
            "WBLongVideoUpscale": {"input": {"required": {}}, "output_node": True}}
        api = {"1": {"class_type": "WBLongVideoUpscale", "inputs": {}}}
        got, why = c.api_for(api, None, r"D:\a.mp4", "k", "")
        self.assertIsNotNone(got, why)

    def test_需要素材但没选时拦下(self):
        api = {"1": {"class_type": "VHS_LoadVideoPath",
                     "inputs": {"video": "D:/no/such.mp4"}}}
        got, why = self._ctl().api_for(api, None, "", "k", "")
        self.assertIsNone(got)
        self.assertIn("选一个视频", why)

    def test_图内路径可用时沿用(self):
        fd, p = tempfile.mkstemp(suffix=".mp4")
        os.close(fd)
        try:
            api = {"1": {"class_type": "VHS_LoadVideoPath", "inputs": {"video": p}}}
            got, why = self._ctl().api_for(api, None, "", "k", "")
            self.assertIsNotNone(got, why)
            self.assertEqual(got["1"]["inputs"]["video"], p)
        finally:
            os.remove(p)

    def test_原生LoadVideo没选素材也拦(self):
        api = {"1": {"class_type": "LoadVideo", "inputs": {"file": "x.mp4"}}}
        got, why = self._ctl().api_for(api, None, "", "k", "")
        self.assertIsNone(got)
        self.assertIn("选一个视频", why)


class TestValidatePrompt(unittest.TestCase):
    INFO = {
        "LoadVideo": {"input": {"required": {"file": ["STRING", {}]}}},
        "SaveVideo": {"input": {"required": {"images": ["IMAGE", {}],
                                             "frame_rate": ["FLOAT", {}]}}},
    }

    def test_缺必填输入被点名(self):
        api = {"4": {"class_type": "SaveVideo", "inputs": {"frame_rate": 24}}}
        issues = rt.validate_prompt(api, self.INFO)
        self.assertTrue(any("缺必填输入 images" in s for s in issues), issues)

    def test_缺插件被点名(self):
        api = {"1": {"class_type": "NoSuchNode", "inputs": {}}}
        self.assertTrue(any("没有节点类型" in s for s in rt.validate_prompt(api, self.INFO)))

    def test_断链被点名(self):
        api = {"9": {"class_type": "SaveVideo",
                     "inputs": {"images": ["404", 0], "frame_rate": 24}}}
        self.assertTrue(any("不存在的节点 #404" in s for s in rt.validate_prompt(api, self.INFO)))

    def test_合法图零问题(self):
        api = {"1": {"class_type": "LoadVideo", "inputs": {"file": "a.mp4"}},
               "4": {"class_type": "SaveVideo",
                     "inputs": {"images": ["1", 0], "frame_rate": 24}}}
        self.assertEqual(rt.validate_prompt(api, self.INFO), [])

    def test_V3动态槽带点连线不算缺必填(self):
        info = {"ComfyMathExpression": {"input": {"required": {
                    "expression": ["STRING", {}],
                    "values": ["COMFY_AUTOGROW_V3", {}]}}},
                "PrimitiveFloat": {"input": {"required": {"value": ["FLOAT", {}]}}}}
        api = {"1": {"class_type": "ComfyMathExpression",
                     "inputs": {"expression": "a + 1", "values.a": ["2", 0]}},
               "2": {"class_type": "PrimitiveFloat", "inputs": {"value": 5}}}
        self.assertEqual(rt.validate_prompt(api, info), [])

    def test_V3动态槽没连线仍报缺(self):
        info = {"ComfyMathExpression": {"input": {"required": {
                    "expression": ["STRING", {}],
                    "values": ["COMFY_AUTOGROW_V3", {}]}}}}
        api = {"1": {"class_type": "ComfyMathExpression", "inputs": {"expression": "a + 1"}}}
        self.assertTrue(any("缺必填输入 values" in s
                            for s in rt.validate_prompt(api, info)))

    def test_素材路径不存在被点名(self):
        info = {"VHS_LoadVideoPath": {"input": {"required": {"video": ["STRING", {}]}}}}
        api = {"1": {"class_type": "VHS_LoadVideoPath", "inputs": {"video": "D:/no/such.mp4"}}}
        self.assertTrue(any("素材文件不存在" in s
                            for s in rt.validate_prompt(api, info)))


class TestUiOldVhsWidgets(unittest.TestCase):
    """VHS 老画布的 widgets_values 是 {名字: 值}：值按名映射，连线不能丢。"""

    INFO = {
        "VHS_LoadVideoPath": {
            "input": {"required": {"video": ["STRING", {}]}},
            "output": ["IMAGE", "INT", "AUDIO", "VHS_VIDEOINFO"]},
        "VHS_VideoCombine": {
            "input": {"required": {"images": ["IMAGE", {}],
                                   "frame_rate": ["FLOAT", {}],
                                   "filename_prefix": ["STRING", {}]}},
            "output": ["VHS_FILENAMES"]},
    }

    def _ui(self):
        return {
            "nodes": [
                {"id": 1, "type": "VHS_LoadVideoPath", "mode": 0,
                 "inputs": [{"name": "video", "type": "STRING", "link": None}],
                 "outputs": [{"name": "IMAGE", "type": "IMAGE", "links": [6]},
                             {"name": "frame_count", "type": "INT", "links": None},
                             {"name": "audio", "type": "AUDIO", "links": None},
                             {"name": "video_info", "type": "VHS_VIDEOINFO", "links": None}],
                 "widgets_values": {"video": "D:/in.mp4"}},
                {"id": 4, "type": "VHS_VideoCombine", "mode": 0,
                 "inputs": [{"name": "images", "type": "IMAGE", "link": 6}],
                 "outputs": [{"name": "Filenames", "type": "VHS_FILENAMES", "links": None}],
                 "widgets_values": {"frame_rate": 24, "filename_prefix": "out"}},
            ],
            "links": [[6, 1, 0, 4, 0, "IMAGE"]],
        }

    def test_字典部件值照名映射(self):
        api, err = rt.ui_to_api(self._ui(), self.INFO)
        self.assertEqual(err, "")
        self.assertEqual(api["1"]["inputs"]["video"], "D:/in.mp4")
        self.assertEqual(api["4"]["inputs"]["filename_prefix"], "out")

    def test_字典部件值不吞连线(self):
        api, err = rt.ui_to_api(self._ui(), self.INFO)
        self.assertEqual(err, "")
        self.assertEqual(api["4"]["inputs"]["images"], ["1", 0])


class TestApplyOutputDir(unittest.TestCase):
    def test_换目录保留文件名(self):
        api = {"1": {"class_type": "SaveVideo",
                    "inputs": {"filename_prefix": "video/out_00001"}}}
        self.assertEqual(rt.apply_output_dir(api, "upscaled"), 1)
        self.assertEqual(api["1"]["inputs"]["filename_prefix"], "upscaled/out_00001")

    def test_留空不改(self):
        api = {"1": {"class_type": "SaveVideo", "inputs": {"filename_prefix": "a/b"}}}
        self.assertEqual(rt.apply_output_dir(api, "  "), 0)
        self.assertEqual(api["1"]["inputs"]["filename_prefix"], "a/b")


class TestApplyInputImage(unittest.TestCase):
    def test_图里没有LoadImage就原样返回(self):
        api = {"1": {"class_type": "VHS_LoadVideoPath", "inputs": {}}}
        self.assertEqual(rt.apply_input_image(api, "E:/in/a.mp4", {}), (0, ""))

    def test_有LoadImage但没选素材要给提醒(self):
        api = {"1": {"class_type": "LoadImage", "inputs": {}}}
        n, warn = rt.apply_input_image(api, "", {})
        self.assertEqual(n, 0)
        self.assertIn("首帧", warn)


class TestReadWorkflow(unittest.TestCase):
    def test_文件不存在(self):
        data, err = rt.read_workflow(os.path.join(tempfile.gettempdir(), "不存在的图.json"))
        self.assertIsNone(data)
        self.assertIn("不存在", err)

    def test_坏JSON(self):
        p = os.path.join(tempfile.mkdtemp(), "bad.json")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("{不是 json")
        data, err = rt.read_workflow(p)
        self.assertIsNone(data)
        self.assertIn("解析失败", err)

    def test_正常读取(self):
        p = os.path.join(tempfile.mkdtemp(), "ok.json")
        with open(p, "w", encoding="utf-8") as fh:
            json.dump({"1": {"class_type": "X"}}, fh)
        data, err = rt.read_workflow(p)
        self.assertEqual(err, "")
        self.assertIn("1", data)

    def test_内容不是对象(self):
        p = os.path.join(tempfile.mkdtemp(), "list.json")
        with open(p, "w", encoding="utf-8") as fh:
            json.dump([1, 2], fh)
        data, err = rt.read_workflow(p)
        self.assertIsNone(data)
        self.assertIn("不是 JSON 对象", err)


if __name__ == "__main__":
    unittest.main()
