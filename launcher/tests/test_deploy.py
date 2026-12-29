# -*- coding: utf-8 -*-
"""部署清单 / 探测 / 代理策略的用例。

重点守两件容易退化的东西：
  1. `expect` / `sha256` 的**元组归一**（清单里 None / 整数 / 元组三种写法混用，
     归一错了会把两个文件的大小错配，UI 上的「不完整」判定就全乱）；
  2. `deploy_inventory` 状态机（就绪 / 不完整 / 缺失 / 待升级；v1.10.0 加版本门槛）——2026-10-30 之前
     verify_deploy 只在临时目录里"看一眼"，没有断言，改坏了也没人知道。
"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import 部署下载 as dw  # noqa: E402
import 部署清单 as dl  # noqa: E402
import 部署资源 as dr  # noqa: E402


class TestExpectNormalize(unittest.TestCase):
    def test_expect_none_整数_元组(self):
        self.assertEqual(dl.expects_of({"check": ("a", "b"), "expect": None}), [None, None])
        self.assertEqual(dl.expects_of({"check": ("a", "b"), "expect": 7}), [7, 7])
        self.assertEqual(dl.expects_of({"check": ("a", "b"), "expect": (1, 2)}), [1, 2])

    def test_元组长短不齐要补齐截断(self):
        self.assertEqual(dl.expects_of({"check": ("a", "b"), "expect": (1,)}), [1, None])
        self.assertEqual(dl.expects_of({"check": ("a",), "expect": (1, 2)}), [1])

    def test_sha256_同样归一(self):
        self.assertEqual(dl.sha256_of({"check": ("a",), "sha256": "x"}), ["x"])
        self.assertEqual(dl.sha256_of({"check": ("a", "b")}), [None, None])
        self.assertEqual(dl.sha256_of({"check": ("a", "b"), "sha256": ("s",)}), ["s", None])


class TestHfPaths(unittest.TestCase):
    def test_默认推导去掉models前缀(self):
        item = {"check": ("models/diffusion_models/x.safetensors",)}
        self.assertEqual(dl.hf_paths_of(item), ["diffusion_models/x.safetensors"])

    def test_显式覆盖优先(self):
        """SeedVR2 的权重在仓库根目录、本地却在 models/SEEDVR2/ 下 —— 推导会 404。"""
        item = {"check": ("models/SEEDVR2/x.safetensors",),
                "hf_path": "x.safetensors"}
        self.assertEqual(dl.hf_paths_of(item), ["x.safetensors"])
        item2 = {"check": ("models/a", "models/b"), "hf_path": ["a", "b"]}
        self.assertEqual(dl.hf_paths_of(item2), ["a", "b"])

    def test_真实清单里SeedVR2两项都写了覆盖(self):
        for key in ("w_seedvr2_fp8", "w_seedvr2_vae"):
            it = dl.by_key(key)
            self.assertIn("hf_path", it, "%s 缺 hf_path 会按 models/ 前缀推导出 404 路径" % key)
            self.assertNotIn("/", dl.hf_paths_of(it)[0])

    def test_真实清单H3仍走推导(self):
        self.assertEqual(dl.hf_paths_of(dl.by_key("w_h3_dit")),
                         ["diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors"])


class TestInventory(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.comfy = os.path.join(self.tmp, "comfy")
        os.makedirs(os.path.join(self.comfy, "models", "SEEDVR2"))
        os.makedirs(os.path.join(self.comfy, "custom_nodes"))

    def _rows(self):
        cfg = {"comfy_dir": self.comfy, "ffmpeg_dir": ""}
        return {r[0]: r for r in dw.deploy_inventory(cfg)}

    def test_缺失(self):
        self.assertEqual(self._rows()["node_manager"][2], "缺失")

    def test_不完整_文件在但太小(self):
        p = os.path.join(self.comfy, "models", "SEEDVR2", "seedvr2_ema_3b_fp8_e4m3fn.safetensors")
        with open(p, "w") as fh:
            fh.write("x" * 100)
        row = self._rows()["w_seedvr2_fp8"]
        self.assertEqual(row[2], "不完整")
        self.assertIn("大小不足", row[3])

    def test_就绪_文件够大(self):
        p = os.path.join(self.comfy, "models", "SEEDVR2", "ema_vae_fp16.safetensors")
        with open(p, "wb") as fh:                       # 稀疏文件：只占元数据，秒建
            fh.truncate(501324814)
        row = self._rows()["w_seedvr2_vae"]
        self.assertEqual(row[2], "就绪")
        self.assertEqual(row[5], 501324814)             # 实际大小

    def test_返回七元组(self):
        self.assertEqual(len(self._rows()["comfy_base"]), 7)

    def test_根目录不存在时判缺失并说明(self):
        cfg = {"comfy_dir": os.path.join(self.tmp, "nope"), "ffmpeg_dir": ""}
        row = {r[0]: r for r in dw.deploy_inventory(cfg)}["comfy_base"]
        self.assertEqual(row[2], "缺失")

    def _comfy_base(self, version):
        with open(os.path.join(self.comfy, "main.py"), "w", encoding="utf-8") as fh:
            fh.write("# comfy\n")
        if version is not None:
            with open(os.path.join(self.comfy, "comfyui_version.py"), "w", encoding="utf-8") as fh:
                fh.write('__version__ = "%s"\n' % version)
        return self._rows()["comfy_base"]

    def test_版本一致才就绪(self):
        row = self._comfy_base("0.50.0")
        self.assertEqual(row[2], "就绪")

    def test_版本不符判待升级并带脚本(self):
        row = self._comfy_base("0.47.3")
        self.assertEqual(row[2], "待升级")
        self.assertIn("当前 v0.47.3 → 锁 v0.50.0", row[3])
        self.assertTrue(row[6])                         # 有安装脚本才能点「升级」

    def test_版本文件缺失也判待升级(self):
        row = self._comfy_base(None)
        self.assertEqual(row[2], "待升级")
        self.assertIn("版本未知", row[3])

    def test_清单底座版本与_versions_锁定一致(self):
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        with open(os.path.join(root, "versions.json"), encoding="utf-8-sig") as fh:
            lock = json.load(fh)
        item = dl.by_key("comfy_base")
        self.assertEqual(item["version"][2], lock["comfyui"]["describe"].lstrip("v"))

    def test_所有带_hf_的条目_path_expect_sha_等长(self):
        for it in dl.DEPLOY_ITEMS:
            if not it.get("hf"):
                continue
            n = len(dl.hf_paths_of(it))
            self.assertEqual(len(dl.expects_of(it)), n, it["key"])
            self.assertEqual(len(dl.sha256_of(it)), n, it["key"])


class TestProxyPolicy(unittest.TestCase):
    def tearDown(self):
        os.environ.pop("HF_PROXY", None)

    def test_ModelScope_永远直连(self):
        os.environ.pop("HF_PROXY", None)
        self.assertEqual(dw.proxy_for("ModelScope"), "")

    def test_境外源跟随探测结果(self):
        os.environ.pop("HF_PROXY", None)
        expected = dw.detect_proxy()[0]
        self.assertEqual(dw.proxy_for("hf-mirror"), expected)

    def test_显式指定对所有源生效(self):
        os.environ["HF_PROXY"] = "http://127.0.0.1:1080"
        self.assertEqual(dw.proxy_for("ModelScope"), "http://127.0.0.1:1080")
        self.assertEqual(dw.proxy_for("hf-mirror"), "http://127.0.0.1:1080")

    def test_none_全部直连(self):
        os.environ["HF_PROXY"] = "none"
        self.assertEqual(dw.proxy_for("ModelScope"), "")
        self.assertEqual(dw.proxy_for("hf-mirror"), "")


class TestDiskCheck(unittest.TestCase):
    def test_need_取_expect_之和(self):
        item = dict(dl.by_key("w_h3_vae"))
        ok, free, need, root = dw.disk_check({"comfy_dir": tempfile.gettempdir()}, item)
        self.assertEqual(need, 2811065184 + 605254808)
        self.assertTrue(isinstance(free, int) and free >= 0)
        self.assertTrue(ok)

    def test_体积未知时给0不假装知道(self):
        item = dict(dl.by_key("comfy_base"))
        ok, _free, need, _root = dw.disk_check({"comfy_dir": tempfile.gettempdir()}, item)
        self.assertEqual(need, 0)
        self.assertTrue(ok)


if __name__ == "__main__":
    unittest.main()


class TestRestoreWorkflows(unittest.TestCase):
    """「恢复」只铺 UI 格式工作流：画布能直接打开；API 图不铺、同名原件不覆盖。"""

    def setUp(self):
        base = tempfile.mkdtemp()
        self.dep = os.path.join(base, "dep")
        os.makedirs(os.path.join(self.dep, "workflows"))
        self.comfy = os.path.join(base, "comfy")
        self.wfdir = os.path.join(self.comfy, "user", "default", "workflows")
        os.makedirs(self.wfdir)
        self.api_fn = "FlashVSR-放大2x-有声素材.json"
        with open(os.path.join(self.dep, "workflows", self.api_fn), "w",
                  encoding="utf-8") as fh:
            json.dump({"1": {"class_type": "X"}}, fh)               # API：不铺
        self.ui_fn = "FlashVSR-放大2x-提速.json"
        with open(os.path.join(self.dep, "workflows", self.ui_fn), "w",
                  encoding="utf-8") as fh:
            json.dump({"nodes": [], "links": []}, fh)               # UI：要铺
        self.canvas = os.path.join(self.wfdir, self.api_fn)
        with open(self.canvas, "w", encoding="utf-8") as fh:
            json.dump({"nodes": [], "links": []}, fh)               # 目录里已有同名原件
        with open(self.canvas, "rb") as fh:
            self.canvas_bytes = fh.read()
        self.cfg = {"deploy_root": self.dep, "comfy_dir": self.comfy}

    def test_只铺UI图(self):
        copied, _skipped, _msg = dw.restore_workflows(self.cfg)
        self.assertEqual(copied, 1)
        self.assertTrue(os.path.exists(
            os.path.join(self.wfdir, "FlashVSR", self.ui_fn)))

    def test_画布原件一字节不动(self):
        dw.restore_workflows(self.cfg)
        with open(self.canvas, "rb") as fh:
            self.assertEqual(fh.read(), self.canvas_bytes)

    def test_再点一次是幂等跳过(self):
        dw.restore_workflows(self.cfg)
        copied, skipped, _msg = dw.restore_workflows(self.cfg)
        self.assertEqual((copied, skipped), (0, 1))

    def test_清单只看目录存在_缺内置模板仍就绪(self):
        rows = {r[0]: r for r in dw.deploy_inventory(self.cfg)}
        self.assertEqual(rows["workflows"][2], "就绪")        # 目录在 = 环境就绪
        self.assertIn("待同步", rows["workflows"][3])          # 内置缺项只作提示

    def test_仅工作流目录不存在才判缺失(self):
        os.remove(self.canvas)                                 # 目录空了也不红
        rows = {r[0]: r for r in dw.deploy_inventory(self.cfg)}
        self.assertEqual(rows["workflows"][2], "就绪")
        os.rmdir(self.wfdir)
        rows = {r[0]: r for r in dw.deploy_inventory(self.cfg)}
        self.assertEqual(rows["workflows"][2], "缺失")
        self.assertIn("目录不存在", rows["workflows"][3])

    def test_画布原件目录不参与部署(self):
        sub = os.path.join(self.dep, "workflows", "SeedVR2-画布原件")
        os.makedirs(sub)
        with open(os.path.join(sub, "seedvr2_upscale_1080p.json"), "w",
                  encoding="utf-8") as fh:
            json.dump({"nodes": []}, fh)
        self.assertNotIn("seedvr2_upscale_1080p.json", dw.workflow_files(self.cfg))
        self.assertEqual(dw.workflow_files(self.cfg),
                         ["FlashVSR/" + self.ui_fn])
        dw.restore_workflows(self.cfg)
        rows = {r[0]: r for r in dw.deploy_inventory(self.cfg)}
        self.assertEqual(rows["workflows"][2], "就绪")

    def test_工作流库目录可配置覆盖(self):
        custom = os.path.join(self.dep, "my-wf-lib")
        cfg = {"deploy_root": self.dep, "workflow_library_dir": custom}
        self.assertEqual(dw.workflow_library_dir(cfg), custom)
        self.assertEqual(dw.workflow_library_dir(self.cfg),
                         os.path.join(self.dep, "workflow-library"))

    def test_仓库子目录映射到模型文件夹(self):
        sub = os.path.join(self.dep, "workflows", "MiniMax")
        os.makedirs(sub)
        with open(os.path.join(sub, "t2v.json"), "w", encoding="utf-8") as fh:
            json.dump({"nodes": []}, fh)
        sub2 = os.path.join(self.dep, "workflows", "ZImage")
        os.makedirs(sub2)
        with open(os.path.join(sub2, "z.json"), "w", encoding="utf-8") as fh:
            json.dump({"nodes": []}, fh)
        sub3 = os.path.join(self.dep, "workflows", "Wan2.2")
        os.makedirs(sub3)
        with open(os.path.join(sub3, "wan.json"), "w", encoding="utf-8") as fh:
            json.dump({"nodes": []}, fh)
        self.assertIn("MiniMax-H3/t2v.json", dw.workflow_files(self.cfg))
        self.assertIn("Z-Image/z.json", dw.workflow_files(self.cfg))
        self.assertIn("Wan2.2/wan.json", dw.workflow_files(self.cfg))
        self.assertEqual(dr._model_folder_for_name("Wan2.2-5B-文生视频T2V.json"), "Wan2.2")
        dw.restore_workflows(self.cfg)
        self.assertTrue(os.path.exists(os.path.join(self.wfdir, "MiniMax-H3", "t2v.json")))
        self.assertTrue(os.path.exists(os.path.join(self.wfdir, "Z-Image", "z.json")))
        self.assertTrue(os.path.exists(os.path.join(self.wfdir, "Wan2.2", "wan.json")))

    def test_根目录UI预设与子目录API同名时仍按模型同步(self):
        """与 API 图同名的 UI 预设放 workflows 根目录，启动器只铺 UI 且归到模型文件夹。"""
        sub = os.path.join(self.dep, "workflows", "SeedVR2")
        os.makedirs(sub)
        api_path = os.path.join(sub, "SeedVR2-放大1080p-标准.json")
        with open(api_path, "w", encoding="utf-8") as fh:
            json.dump({"1": {"class_type": "X"}}, fh)              # API：跳过
        root_ui = os.path.join(self.dep, "workflows", "SeedVR2-放大1080p-标准.json")
        with open(root_ui, "w", encoding="utf-8") as fh:
            json.dump({"nodes": [{"id": 1}], "links": []}, fh)      # 根目录 UI：按前缀归属 SeedVR2
        self.assertIn("SeedVR2/SeedVR2-放大1080p-标准.json", dw.workflow_files(self.cfg))
        dw.restore_workflows(self.cfg)
        dst = os.path.join(self.wfdir, "SeedVR2", "SeedVR2-放大1080p-标准.json")
        with open(dst, encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), {"nodes": [{"id": 1}], "links": []})


class TestWorkflowLibraryDir(unittest.TestCase):
    """v1.10.3：工作流实体放部署包 workflow-library/，ComfyUI 经目录联接读取。"""

    @unittest.skipUnless(os.name == "nt", "目录联接仅 Windows")
    def test_目录不存在时自动建库并联接(self):
        base = tempfile.mkdtemp()
        dep = os.path.join(base, "dep")
        comfy = os.path.join(base, "comfy")
        cfg = {"deploy_root": dep, "comfy_dir": comfy}
        dst = dw.ensure_workflow_dir(cfg)
        lib = os.path.join(dep, "workflow-library")
        self.assertEqual(dst, os.path.join(comfy, "user", "default", "workflows"))
        self.assertTrue(os.path.isdir(dst))
        self.assertTrue(os.path.isdir(lib))
        self.assertTrue(os.path.samefile(dst, lib))
        self.assertTrue(os.path.isdir(os.path.join(lib, "Kandinsky")))


class TestAutoSyncWorkflows(unittest.TestCase):
    """v1.10.2：内置模板自动同步 + manifest 语义（根因修复回归）。"""

    def setUp(self):
        base = tempfile.mkdtemp()
        self.dep = os.path.join(base, "dep")
        os.makedirs(os.path.join(self.dep, "workflows"))
        self.comfy = os.path.join(base, "comfy")
        self.wfdir = os.path.join(self.comfy, "user", "default", "workflows")
        os.makedirs(self.wfdir)
        self.fn = "Kandinsky-ImageSR-2.0-Flash-4倍放大.json"
        self.src = os.path.join(self.dep, "workflows", self.fn)
        self._write(self.src, {"nodes": [{"id": 1}]})
        self.dst = os.path.join(self.wfdir, "Kandinsky", self.fn)
        self.cfg = {"deploy_root": self.dep, "comfy_dir": self.comfy}

    @staticmethod
    def _write(path, data):
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False)

    def _read(self, path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)

    def test_启动同步只补新增且幂等(self):
        self.assertEqual(dw.auto_sync_workflows(self.cfg)[:2], (1, 0))
        self.assertEqual(self._read(self.dst), {"nodes": [{"id": 1}]})
        self.assertEqual(dw.auto_sync_workflows(self.cfg)[:2], (0, 0))

    def test_用户删掉内置件后自动同步不复活_显式恢复才补回(self):
        dw.auto_sync_workflows(self.cfg)
        os.remove(self.dst)
        self.assertEqual(dw.auto_sync_workflows(self.cfg)[:2], (0, 0))
        self.assertFalse(os.path.exists(self.dst))
        copied, _skipped, _msg = dw.restore_workflows(self.cfg)
        self.assertEqual(copied, 1)
        self.assertTrue(os.path.exists(self.dst))

    def test_用户改过的内置件永不被覆盖(self):
        dw.auto_sync_workflows(self.cfg)
        self._write(self.dst, {"nodes": [{"id": 999}]})        # 用户保存了修改
        self._write(self.src, {"nodes": [{"id": 2}]})          # 仓库模板也升级了
        self.assertEqual(dw.auto_sync_workflows(self.cfg)[:2], (0, 0))
        self.assertEqual(self._read(self.dst), {"nodes": [{"id": 999}]})
        dw.restore_workflows(self.cfg)                         # 显式恢复也不覆盖
        self.assertEqual(self._read(self.dst), {"nodes": [{"id": 999}]})

    def test_未改过的内置件随模板更新(self):
        dw.auto_sync_workflows(self.cfg)
        self._write(self.src, {"nodes": [{"id": 2}]})
        self.assertEqual(dw.auto_sync_workflows(self.cfg)[:2], (0, 1))  # 新增 0 / 更新 1
        self.assertEqual(self._read(self.dst), {"nodes": [{"id": 2}]})
        self.assertEqual(dw.auto_sync_workflows(self.cfg)[:2], (0, 0))

    def test_用户同名原件不被自动同步覆盖(self):
        os.makedirs(os.path.dirname(self.dst), exist_ok=True)
        self._write(self.dst, {"nodes": [{"id": 7}]})           # 用户自己的文件
        self._write(self.src, {"nodes": [{"id": 1}]})           # 仓库同名新模板
        self.assertEqual(dw.auto_sync_workflows(self.cfg)[:2], (0, 0))
        self.assertEqual(self._read(self.dst), {"nodes": [{"id": 7}]})
        dw.restore_workflows(self.cfg)
        self.assertEqual(self._read(self.dst), {"nodes": [{"id": 7}]})


if __name__ == "__main__":
    unittest.main()
