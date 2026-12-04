# -*- coding: utf-8 -*-
"""部署脚本 / 启动器壳层的静态守卫。

PowerShell 没有轻量单测框架，但下面这些行为一旦改回去就是线上事故：
  · 批量脚本失败却 exit 0 → 启动器 / 计划任务以为成功；
  · 无音轨素材硬接 audio → VHS 第一个节点报错；猜「无」→ 静默丢原声；
  · 下载校验用 >= → 超长残件被当成完整文件；
  · 发版关掉 TLS 校验 → GH_TOKEN 暴露给中间人。
所以按文本钉死关键结构，改坏时这条用例先红。
"""
import json
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8-sig") as fh:
        return fh.read()


class TestBatchExitCode(unittest.TestCase):
    def test_方案二失败时非零退出(self):
        self.assertIn("if ($fail -gt 0) { exit 1 }", read("02-FlashVSR/批量放大.ps1"))

    def test_方案三目录模式统计缺失并失败(self):
        text = read("03-SeedVR2/批量放大.ps1")
        self.assertIn("$missing = 0", text)
        self.assertIn("$missing++", text)
        self.assertIn("if ($missing -gt 0)", text)
        self.assertIn("exit 1", text)


class TestOverwriteGuards(unittest.TestCase):
    """SeedVR2 的 CLI 先写「输入名.mp4」再改名；同目录会覆盖源文件，必须拒绝。"""

    def test_SeedVR2拒绝输入输出同目录(self):
        self.assertIn("输出目录不能与输入目录相同", read("03-SeedVR2/批量放大.ps1"))

    def test_搬运失败必须走终止错误(self):
        self.assertIn("Move-Item -Path $new[0] -Destination $outFile -Force -ErrorAction Stop",
                      read("02-FlashVSR/批量放大.ps1"))
        text = read("03-SeedVR2/批量放大.ps1")
        self.assertIn("-Destination $dst -Force -ErrorAction Stop", text)


class TestDownloadHangGuards(unittest.TestCase):
    def test_curl静默进度并设超时(self):
        text = read("launcher/部署下载.py")
        self.assertIn('"-sS"', text)
        self.assertIn('"--max-time", "7200"', text)

    def test_分段下载不再留无人读取的stderr管道(self):
        self.assertIn("stderr=subprocess.DEVNULL", read("launcher/部署下载.py"))


class TestFlashVsrAudio(unittest.TestCase):
    def setUp(self):
        self.text = read("02-FlashVSR/批量放大.ps1")

    def test_提供显式音轨开关(self):
        self.assertIn("[switch]$HasAudio", self.text)
        self.assertIn("[switch]$NoAudio", self.text)
        self.assertIn("throw '-HasAudio 与 -NoAudio 只能二选一'", self.text)

    def test_无音轨不再硬接audio(self):
        # 旧写法是工作流里无条件写 audio = @('1', 2)
        self.assertNotIn("\n        audio = @('1', 2)", self.text)
        self.assertIn("if ($hasAudio) { $prompt['4'].inputs['audio'] = @('1', 2) }", self.text)

    def test_探测失败要求显式二选一(self):
        self.assertIn("if ($null -eq $probe)", self.text)
        self.assertIn("请加 -HasAudio 或 -NoAudio", self.text)


class TestCommonIntegrity(unittest.TestCase):
    def setUp(self):
        self.text = read("common.ps1")

    def test_音轨探测是三态(self):
        self.assertIn("function Test-HasAudio", self.text)
        self.assertIn("$null  = 判断不了", self.text)
        self.assertIn("if ($LASTEXITCODE -ne 0) { return $null }", self.text)

    def test_大小未知时拒绝空文件(self):
        self.assertIn("if ($got -le 0)", self.text)

    def test_资产下载要求精确大小(self):
        self.assertIn("(Get-Item $OutFile).Length -eq $ExpectSize", self.text)
        self.assertNotIn("(Get-Item $OutFile).Length -ge $ExpectSize", self.text)

    def test_HF下载带SHA256校验(self):
        self.assertIn("$shaMap", self.text)
        self.assertIn("Get-FileHash $target -Algorithm SHA256", self.text)

    def test_SeedVR2按显存自动选档(self):
        self.assertIn("function Resolve-SeedVr2Profile", self.text)
        self.assertIn("Get-GpuTotalVramMB", self.text)
        self.assertIn("请显式指定：-Profile 12g / 16g / 24g / custom", self.text)


class TestLauncherShell(unittest.TestCase):
    def test_用LASTEXITCODE取脚本退出码(self):
        text = read("launcher/controllers/tasks.py")
        self.assertIn("$global:LASTEXITCODE = 0; & ", text)
        self.assertNotIn("if ($?) { 0 } else { 1 }", text)

    def test_发版不再关闭证书校验(self):
        text = read("launcher/发版.py")
        self.assertIn("ssl.create_default_context()", text)
        self.assertNotIn("verify_mode = ssl.CERT_NONE", text)
        self.assertNotIn("check_hostname = False", text)
        self.assertIn("SHA256SUMS", text)
        self.assertIn("remote_sha256", text)

    def test_SeedVR2默认档位是auto(self):
        self.assertIn("[string]$Profile = 'auto'", read("03-SeedVR2/批量放大.ps1"))
        self.assertIn("[string]$Profile = 'auto'", read("03-SeedVR2/安装SeedVR2.ps1"))


class TestQualityDefaultsFrozen(unittest.TestCase):
    """画质默认值在拿到同素材基准（VMAF/体积/耗时）之前不许改；改这里必须附基准。"""

    def test_FlashVSR默认(self):
        text = read("02-FlashVSR/批量放大.ps1")
        self.assertIn("[int]$Crf = 17", text)
        self.assertIn("[ValidateSet(2, 3, 4)][int]$Scale = 4", text)
        self.assertIn("[string]$Mode = 'tiny'", text)

    def test_SeedVR2各档默认(self):
        text = read("03-SeedVR2/批量放大.ps1")
        self.assertIn("Res = 1080; Batch = 5;  Swap = 24", text)
        self.assertIn("Res = 1080; Batch = 9;  Swap = 16", text)
        self.assertIn("Res = 1080; Batch = 21; Swap = 0", text)


class TestDependencyLock(unittest.TestCase):
    def test_底座按索引锁torch(self):
        text = read("00-ComfyUI底座/安装ComfyUI.ps1")
        self.assertIn("torch==2.14.0", text)
        self.assertIn("torch==2.11.0", text)
        self.assertIn("constraints-torch.txt", text)

    def test_节点依赖带约束(self):
        text = read("common.ps1")
        self.assertIn("constraints-torch.txt", text)
        self.assertIn("$pipArgs += @('-c', $torchConstraints)", text)


class TestVersionLock(unittest.TestCase):
    def test_锁文件结构完整(self):
        with open(os.path.join(ROOT, "versions.json"), encoding="utf-8") as fh:
            v = json.load(fh)
        self.assertEqual(v["schema"], 1)
        for key in ("comfyui",):
            self.assertRegex(v[key]["commit"], r"^[0-9a-f]{40}$")
        for name in ("ComfyUI-VideoHelperSuite", "ComfyUI-FlashVSR_Ultra_Fast",
                     "seedvr2_videoupscaler", "ComfyUI-Manager"):
            self.assertRegex(v["nodes"][name]["commit"], r"^[0-9a-f]{40}$", name)
        for repo, rev in v["hf"].items():
            self.assertRegex(rev, r"^[0-9a-f]{40}$", repo)

    def test_安装脚本用锁定版本且支持Latest(self):
        for rel in ("00-ComfyUI底座/安装ComfyUI.ps1", "02-FlashVSR/安装FlashVSR.ps1",
                    "03-SeedVR2/安装SeedVR2.ps1"):
            text = read(rel)
            self.assertIn("Get-VersionPin", text, rel)
            self.assertIn("-Latest", text, rel)

    def test_卸载入口(self):
        for rel in ("00-ComfyUI底座/安装ComfyUI.ps1",
                    "02-FlashVSR/安装FlashVSR.ps1", "03-SeedVR2/安装SeedVR2.ps1",
                    "版本管理.ps1"):
            self.assertIn("Remove-ProjectPath", read(rel), rel)

    def test_HF下载按revision(self):
        text = read("common.ps1")
        self.assertIn("[string]$Revision = 'main'", text)
        self.assertIn("/resolve/$Revision/", text)
        self.assertIn("function Resolve-HfRevision", text)
        self.assertIn("Set-VersionLock", text)


if __name__ == "__main__":
    unittest.main()
