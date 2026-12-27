# -*- coding: utf-8 -*-
"""显存档位纯函数 + 按档位同步 LTX 工作流回归测试。"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import 部署清单 as dl  # noqa: E402
import 部署下载 as dw  # noqa: E402
import 部署资源 as dr  # noqa: E402
import 运行时 as rt  # noqa: E402


class TestProfilePure(unittest.TestCase):
    def test_normalize_profile_接受常见写法(self):
        self.assertEqual(rt.normalize_profile("12g"), "12g")
        self.assertEqual(rt.normalize_profile("12GB"), "12g")
        self.assertEqual(rt.normalize_profile("16"), "16g")
        self.assertEqual(rt.normalize_profile("16 G"), "16g")
        self.assertEqual(rt.normalize_profile("auto"), "")
        self.assertEqual(rt.normalize_profile(None), "")

    def test_profile_for_vram_按显存分档(self):
        self.assertEqual(rt.profile_for_vram(12.0), "12g")
        self.assertEqual(rt.profile_for_vram(11.8), "12g")
        self.assertEqual(rt.profile_for_vram(16.0), "16g")
        self.assertEqual(rt.profile_for_vram(None), "12g")
        self.assertEqual(rt.profile_for_vram(0), "12g")

    def test_resolve_profile_显式配置优先_auto才探测(self):
        self.assertEqual(rt.resolve_profile("16g", gpu_gb=12.0), ("16g", "config"))
        self.assertEqual(rt.resolve_profile("auto", gpu_gb=16.0), ("16g", "auto"))
        self.assertEqual(rt.resolve_profile("", gpu_gb=12.0), ("12g", "auto"))
        self.assertEqual(rt.resolve_profile("auto", gpu_gb=None, detect=False),
                         ("12g", "default"))

    def test_profile_matches_gpu_拿不到显存不打扰(self):
        self.assertTrue(rt.profile_matches_gpu("12g", None))
        self.assertTrue(rt.profile_matches_gpu("12g", 12.0))
        self.assertTrue(rt.profile_matches_gpu("16g", 16.0))
        self.assertFalse(rt.profile_matches_gpu("12g", 16.0))

    def test_workflow_profile_dest_剥掉档位目录并过滤(self):
        ok, dest = rt.workflow_profile_dest("LTX-2.5/12G/LTX-2.5-T2V.json", "12g")
        self.assertTrue(ok)
        self.assertEqual(dest, "LTX-2.5/LTX-2.5-T2V.json")
        ok, dest = rt.workflow_profile_dest("LTX-2.5/12G/LTX-2.5-T2V.json", "16g")
        self.assertFalse(ok)
        self.assertEqual(dest, "LTX-2.5/LTX-2.5-T2V.json")
        ok, dest = rt.workflow_profile_dest("Wan2.2/wan.json", "12g")
        self.assertTrue(ok)
        self.assertEqual(dest, "Wan2.2/wan.json")


class TestProfileWorkflowSync(unittest.TestCase):
    """切换显存档位时：同一份 LTX 工作流在目标位置更新为对应档位预设。"""

    def setUp(self):
        base = tempfile.mkdtemp()
        self.dep = os.path.join(base, "dep")
        self.comfy = os.path.join(base, "comfy")
        self.wfdir = os.path.join(self.comfy, "user", "default", "workflows")
        os.makedirs(self.wfdir)
        for prof, marker in (("12G", 12), ("16G", 16)):
            d = os.path.join(self.dep, "workflows", "LTX-2.5", prof)
            os.makedirs(d)
            with open(os.path.join(d, "LTX-2.5-T2V.json"), "w", encoding="utf-8") as fh:
                json.dump({"nodes": [{"id": marker}]}, fh)
        with open(os.path.join(self.dep, "workflows", "LTX-2.5", "README.json"),
                  "w", encoding="utf-8") as fh:
            json.dump({"nodes": [{"id": 0}]}, fh)       # 不带档位的共用文件
        self.cfg = {"deploy_root": self.dep, "comfy_dir": self.comfy,
                    "vram_profile": "12g"}
        self.dst = os.path.join(self.wfdir, "LTX-2.5", "LTX-2.5-T2V.json")

    def _read(self, path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)

    def test_只列出当前档位的工作流(self):
        files = dw.workflow_files(self.cfg)
        self.assertEqual(files, ["LTX-2.5/LTX-2.5-T2V.json",
                                 "LTX-2.5/README.json"])
        self.cfg["vram_profile"] = "16g"
        self.assertEqual(dw.workflow_files(self.cfg),
                         ["LTX-2.5/LTX-2.5-T2V.json", "LTX-2.5/README.json"])
        self.assertTrue(os.path.exists(os.path.join(
            self.dep, "workflows", "LTX-2.5", "12G", "LTX-2.5-T2V.json")))

    def test_切换档位后目标文件更新为对应预设_不出现两套(self):
        self.assertEqual(dw.auto_sync_workflows(self.cfg)[:2], (2, 0))
        self.assertEqual(self._read(self.dst), {"nodes": [{"id": 12}]})
        self.cfg["vram_profile"] = "16g"
        self.assertEqual(dw.auto_sync_workflows(self.cfg)[:2], (0, 1))
        self.assertEqual(self._read(self.dst), {"nodes": [{"id": 16}]})
        # 目标目录里只有同一份文件，不并排出现 12G/16G 两套
        names = []
        for root, _dirs, files in os.walk(os.path.join(self.wfdir, "LTX-2.5")):
            names.extend(files)
        self.assertEqual(sorted(names), ["LTX-2.5-T2V.json", "README.json"])

    def test_用户改过的档位工作流不被覆盖(self):
        dw.auto_sync_workflows(self.cfg)
        with open(self.dst, "w", encoding="utf-8") as fh:
            json.dump({"nodes": [{"id": 999}]}, fh)
        self.cfg["vram_profile"] = "16g"
        self.assertEqual(dw.auto_sync_workflows(self.cfg)[:2], (0, 0))
        self.assertEqual(self._read(self.dst), {"nodes": [{"id": 999}]})


class TestLtxDeployItems(unittest.TestCase):
    def test_清单包含_ltx25_四项且可定位(self):
        items = [it for it in dl.DEPLOY_ITEMS if it.get("group") == "ltx25"]
        self.assertEqual([it["key"] for it in items],
                         ["w_ltx_dit", "w_ltx_te", "w_ltx_vae", "w_ltx_upscaler"])
        for it in items:
            self.assertTrue(it.get("manual"), it["key"])
            self.assertTrue(it.get("hf"), it["key"])
            self.assertEqual(len(dl.hf_paths_of(it)), len(it["check"]), it["key"])
            self.assertEqual(len(dl.expects_of(it)), len(it["check"]), it["key"])

    def test_目录映射支持_ltx25(self):
        self.assertIn("LTX-2.5", dr.MODEL_FOLDERS)
        self.assertEqual(dr._model_folder_for_name("LTX-2.5-T2V.json"), "LTX-2.5")


class TestLtxWorkflowFiles(unittest.TestCase):
    """仓库内置的 LTX-2.5 工作流：六个文件、档位参数与模型选择正确。"""

    def _wf_path(self, prof, kind):
        base = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return os.path.join(base, "workflows", "LTX-2.5", prof,
                            "LTX-2.5-%s.json" % kind)

    @staticmethod
    def _load(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)

    def test_六份工作流都是有效UI图且档位参数正确(self):
        for prof in ("12G", "16G"):
            for kind in ("T2V", "I2V", "FLF2V"):
                data = self._load(self._wf_path(prof, kind))
                self.assertIsInstance(data.get("nodes"), list)
                sgs = data.get("definitions", {}).get("subgraphs", [])
                self.assertEqual(len(sgs), 1, (prof, kind))
                inner = sgs[0]["nodes"]
                vae_bf16 = "ltx-2.5-video-vae-bf16.safetensors"
                vae_conv = "ltx-2.5-video-vae-conv-bf16.safetensors"
                vaes = [n["widgets_values"][0] for n in inner
                        if n.get("type") == "VAELoader"]
                if prof == "12G":
                    self.assertIn(vae_conv, vaes)
                    self.assertNotIn(vae_bf16, vaes)
                else:
                    self.assertIn(vae_bf16, vaes)
                    self.assertNotIn(vae_conv, vaes)
                clips = [n["widgets_values"][0] for n in inner
                         if n.get("type") == "CLIPLoader"]
                self.assertTrue(clips)
                self.assertFalse(any("gemma4_e2b" in c for c in clips), (prof, kind))
                mains = [n for n in data["nodes"] if n.get("id") in (405, 398, 251)]
                self.assertEqual(len(mains), 1)
                self.assertIn(
                    "ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors",
                    str(mains[0]["widgets_values"]))
                sv = [n for n in data["nodes"] if n.get("type") == "SaveVideo"][0]
                self.assertIn(prof, sv["widgets_values"][0])
                rs = [n for n in data["nodes"] if n.get("type") == "ResolutionSelector"]
                if kind == "FLF2V":
                    self.assertEqual(mains[0]["widgets_values"][3:5],
                                     [960, 544] if prof == "12G" else [1280, 720])
                else:
                    self.assertEqual(rs[0]["widgets_values"][1],
                                     0.5 if prof == "12G" else 0.9)


if __name__ == "__main__":
    unittest.main()