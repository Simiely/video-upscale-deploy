# 部署清单 · 缺失检测数据源（纯数据模块，零逻辑）
#
# 每项字段：
#   key     唯一键（UI / 回调用）
#   group   归属分组键（见文件末尾 GROUPS；决定卡片放哪一格）
#   name    中文展示名
#   root    判定文件相对的根：配置键名（"comfy_dir" / "ffmpeg_dir"）或绝对路径
#   check   判定文件列表（相对 root；全部存在才算就绪）
#   expect  期望字节数（None = 目录型/不单文件校验；整数 = 每个 check 文件都按它校验；
#           元组 = 与 check 一一对应的逐文件期望值）
#   hf      HF 仓库（"org/repo"）；有它才能「下载」单文件
#   hf_path **可选**：仓库内路径的显式覆盖（字符串或与 check 等长的列表）。
#           不写时按「check 去掉 models/ 前缀」推导 —— 那对 H3 成立（仓库里就是
#           diffusion_models/…、vae/…），但 SeedVR2 的权重在仓库**根目录**，
#           本地却落在 models/SEEDVR2/ 下，推导会得到 SEEDVR2/xxx 而 404
#           （2026-10-30 加 --remote 对账时才发现）。
#   script  一键安装脚本（相对 deploy_root；"" = 暂无脚本）
#   installer  内置 Python 安装器名（v1.4.0；"ffmpeg" = 走 运行时.install_ffmpeg，不用 .ps1）
#   install_bytes  脚本/内置安装器的估算体积（v1.4.0；仅用于「磁盘空间预检」）
#   version **可选**：版本门槛（相对 root 的文件, 提取版本号的正则, 期望版本）。
#           文件都在但版本不一致 → 状态「待升级」，动作按钮显示「升级」（v1.10.0，ComfyUI 底座用）
#   desc    一句话描述
#
# 数据实测于 2026-10-26，与 docs/交接-缺失下载部署.md §4 一致。
# ★ 体积口径（AGENTS 约定）：一律 1 GB = 10⁹ 字节（HuggingFace 口径）。
#   desc 里的人读数字必须与 expect 字节数同口径换算，别抄 Windows 资源管理器的 GiB 值
#   （GiB 比 GB 小约 7%：20.97 GB 在资源管理器里显示 19.53 GiB）。
# w_seedvr2_fp8 / w_seedvr2_vae 两项目标大小由 hf-mirror API 于 2026-10-26 复核补全。
# H3 四项的 hf / expect 由 hf-mirror tree API 逐文件实测（字节数取 API 原值，不是"整数 GB 估算"）。
#
# ★ 为什么分组（v1.2.26）：这个工具同时挂着三条工作流（FlashVSR / SeedVR2 / MiniMax H3），
#   每条工作流要部署的东西不一样，用户只需要装自己会用的那条。所以按"公共 + 各工作流"组织，
#   组内自洽、组间独立 —— 看起来才知道"这堆东西是给谁用的"。
#
# 注意：权重落点以各安装脚本为准（SeedVR2 装到 models\SEEDVR2，H3 走 ComfyUI 原生目录）。

GROUPS = (
    # (分组键, 卡片标题, 一句话说明)
    ("common", "公共组件", "所有工作流都要用的底座与通用依赖"),
    ("flashvsr", "FlashVSR", "方案二 · 快速的视频超分（ComfyUI 节点 + 权重）"),
    ("seedvr2", "SeedVR2", "方案三 · 高质量视频修复/放大（ComfyUI 节点 + 权重）"),
    ("h3", "MiniMax H3", "方案四 · 文生视频 / 图生视频（ComfyUI 原生目录）"),
    ("wan_common", "Wan 2.2 公共", "Wan 2.2 5B 与 A14B 共用：UMT5 文本编码器"),
    ("wan5b", "Wan 2.2 5B", "方案五 · 轻量文生/图生视频（ComfyUI 原生，8GB 显存可跑）"),
    ("wan14b", "Wan 2.2 A14B", "方案六 · 高画质文生/图生视频（Q4_K_M GGUF + 4 步加速 LoRA）"),
    ("ltx25", "LTX-2.5", "方案七 · 22B 蒸馏文生/图生/首尾帧视频（12G/16G 档位预设）"),
    ("image_common", "图片公共", "图片模型共用 VAE：ae.safetensors（Kandinsky 4B 与 Z-Image 都要）"),
    ("image_upscale", "图片超分", "Kandinsky ImageSR 2.0 · 图片放大（Flash 2B 节点 + 权重 / 4B 权重）"),
    ("image_gen", "图片生成", "Z-Image Turbo INT8 · 文生图（扩散模型 + 文本编码器）"),
)

DEPLOY_ITEMS = (
    # ---------- 公共：ComfyUI 底座 ----------
    dict(key="comfy_base", group="common", name="ComfyUI 底座", root="comfy_dir",
         check=("main.py",), expect=None,
         version=("comfyui_version.py", r'__version__\s*=\s*"([^"]+)"', "0.50.0"),
         script="00-ComfyUI底座/安装ComfyUI.ps1",
         desc="ComfyUI 主程序（{comfy_dir}）"),
    dict(key="comfy_py", group="common", name="ComfyUI Python", root="comfy_dir",
         check=(".venv/Scripts/python.exe",), expect=None,
         script="00-ComfyUI底座/安装ComfyUI.ps1",
         desc="ComfyUI 虚拟环境 Python（{comfy_dir}）"),
    dict(key="node_manager", group="common", name="ComfyUI-Manager", root="comfy_dir",
         check=("custom_nodes/ComfyUI-Manager",), expect=None,
         script="00-ComfyUI底座/安装ComfyUI.ps1",
         desc="节点管理器（ltdrdata/ComfyUI-Manager）"),
    dict(key="node_vhs", group="common", name="VideoHelperSuite", root="comfy_dir",
         check=("custom_nodes/ComfyUI-VideoHelperSuite",), expect=None,
         script="02-FlashVSR/安装FlashVSR.ps1",   # 顺带装，属于公共视频读写节点
         desc="视频读写节点（Kosinkadink），与 ffmpeg 配合"),
    dict(key="ffmpeg", group="common", name="ffmpeg", root="ffmpeg_dir",
         check=("ffmpeg.exe",), expect=None,
         script="", installer="ffmpeg", install_bytes=200 * 1024 * 1024,
         desc="视频封装/转码（{ffmpeg_dir}）· 内置安装器走 BtbN gpl 包，含 rawvideo + libx265"),

    # ---------- 公共：内置方案的工作流 ----------
    # check 留空 = 动态判定：以部署仓库 workflows/ 下实际有哪些 json 为准（运行时补全），
    # 这样上游加了新工作流，清单自动跟上，不用改代码。
    dict(key="workflows", group="common", name="工作流目录", root="comfy_dir",
         check=(), expect=None, restore="workflows", script="",
         desc="内置 UI 工作流模板（实体在 workflow-library/<模型>/，ComfyUI 经目录联接读取；启动自动补齐，仅目录不存在才判缺失）"),

    # ---------- 方案二：FlashVSR ----------
    dict(key="node_flashvsr", group="flashvsr", name="FlashVSR 节点", root="comfy_dir",
         check=("custom_nodes/ComfyUI-FlashVSR_Ultra_Fast",), expect=None,
         script="02-FlashVSR/安装FlashVSR.ps1",
         desc="方案二引擎节点（lihaoyun6）"),
    dict(key="w_flashvsr", group="flashvsr", name="FlashVSR v1.1 权重", root="comfy_dir",
         check=("models/FlashVSR-v1.1",), expect=None,  # 目录型；全仓 8 文件 ≈ 6.47 GB
         script="02-FlashVSR/安装FlashVSR.ps1",
         desc="JunhaoZhuang/FlashVSR-v1.1（约 6.95 GB）"),

    # ---------- 方案三：SeedVR2 ----------
    dict(key="node_seedvr2", group="seedvr2", name="SeedVR2 节点", root="comfy_dir",
         check=("custom_nodes/seedvr2_videoupscaler",), expect=None,
         script="03-SeedVR2/安装SeedVR2.ps1",
         desc="方案三引擎节点（numz，v2.5.24）"),
    dict(key="w_seedvr2_fp8", group="seedvr2", name="SeedVR2 3B FP8 权重", root="comfy_dir",
         check=("models/SEEDVR2/seedvr2_ema_3b_fp8_e4m3fn.safetensors",),
         expect=3391544696,  # 3.39 GB（ModelScope API 2026-10-30 复核，与远端逐字节一致）
         hf="numz/SeedVR2_comfyUI",
         hf_path="seedvr2_ema_3b_fp8_e4m3fn.safetensors",   # 仓库根目录，不在 SEEDVR2/ 下
         sha256=("3bf1e43ebedd570e7e7a0b1b60d6a02e105978f505c8128a241cde99a8240cff",),
         script="03-SeedVR2/安装SeedVR2.ps1",
         desc="numz/SeedVR2_comfyUI · 3.39 GB"),
    dict(key="w_seedvr2_vae", group="seedvr2", name="SeedVR2 VAE", root="comfy_dir",
         check=("models/SEEDVR2/ema_vae_fp16.safetensors",),
         expect=501324814,  # 0.50 GB（ModelScope API 2026-10-30 复核，与远端逐字节一致）
         hf="numz/SeedVR2_comfyUI",
         hf_path="ema_vae_fp16.safetensors",                # 仓库根目录
         sha256=("20678548f420d98d26f11442d3528f8b8c94e57ee046ef93dbb7633da8612ca1",),
         script="03-SeedVR2/安装SeedVR2.ps1",
         desc="numz/SeedVR2_comfyUI · 0.50 GB"),

    # ---------- 方案四：MiniMax H3（huggingface 单文件补下） ----------
    dict(key="w_h3_dit", group="h3", name="H3 扩散模型", root="comfy_dir",
         check=("models/diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors",),
         expect=20970379616, hf="Comfy-Org/MiniMax-H3",
         sha256=("e889202c41dafb67b10d67b97f0d8541508036a6090af23425a5c2615d03c47a",),
         script="", desc="Comfy-Org/MiniMax-H3 · 20.97 GB"),
    dict(key="w_h3_te", group="h3", name="H3 文本编码器", root="comfy_dir",
         check=("models/text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors",),
         expect=15687142551, hf="Comfy-Org/MiniMax-H3",
         sha256=("35a88d51044231fe332301d7a62aa81e3f2cba62febeb446e2c1e3e0ef76f2c6",),
         script="", desc="Comfy-Org/MiniMax-H3 · 15.69 GB"),
    dict(key="w_h3_vae", group="h3", name="H3 双 VAE", root="comfy_dir",
         check=("models/vae/minimax_h3_video_vae_int8_convrot.safetensors",
                "models/vae/minimax_h3_audio_vae_fp32.safetensors"),
         expect=(2811065184, 605254808),          # 逐文件期望值（与 check 一一对应）
         hf="Comfy-Org/MiniMax-H3", script="",
         sha256=("52a2c8c73583c86e4f41cdcce3a6ad0ea562987bc0bf3d60a0cef5f5c8e60c0e",
                 "8e505d95dd1561d47abd43d4238fd40d9bb1ae9e147ed0a4cba778d76ae4db48"),
         desc="Comfy-Org/MiniMax-H3 · 2.81 + 0.61 GB"),
    dict(key="w_h3_lora", group="h3", name="H3 turbo LoRA", root="comfy_dir",
         check=("models/loras/minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors",),
         expect=1956193000, hf="Comfy-Org/MiniMax-H3",
         sha256=("2339acdf19bfe123f46b971ea35d367a84adb85de43627e1eceafa5a5b2b111e",),
         script="", desc="MiniMax-H3 · 1.96 GB"),

    # ---------- 方案五 / 六：Wan 2.2（5B 原生 + A14B Q4_K_M GGUF + 4 步 LoRA） ----------
    # 文件大小与 sha256 取自 HuggingFace API（2026-12-25 实测），按 1 GB = 10^9 字节换算。
    # 5B 与 A14B 共用文本编码器；两条工作流也各自独立，A14B 额外需要 ComfyUI-GGUF 节点。
    dict(key="w_wan_te", group="wan_common", name="Wan 2.2 文本编码器", root="comfy_dir",
         check=("models/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",),
         expect=6735906897, hf="Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
         hf_path="split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
         sha256=("c3355d30191f1f066b26d93fba017ae9809dce6c627dda5f6a66eaa651204f68",),
         script="", desc="UMT5-XXL FP8 · 6.74 GB · 5B 与 A14B 共用"),
    dict(key="w_wan5b_dit", group="wan5b", name="Wan 2.2 5B 扩散模型", root="comfy_dir",
         check=("models/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors",),
         expect=9999658848, hf="Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
         hf_path="split_files/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors",
         sha256=("456f901338bd9eadbded3828b819109a9b68e8a525ca5cf8d0049a69fcfeca1e",),
         script="", desc="TI2V-5B FP16 · 10.00 GB · 720p/24fps · Apache 2.0"),
    dict(key="w_wan5b_vae", group="wan5b", name="Wan 2.2 VAE", root="comfy_dir",
         check=("models/vae/wan2.2_vae.safetensors",),
         expect=1409400960, hf="Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
         hf_path="split_files/vae/wan2.2_vae.safetensors",
         sha256=("e40321bd36b9709991dae2530eb4ac303dd168276980d3e9bc4b6e2b75fed156",),
         script="", desc="Wan 2.2 VAE · 1.41 GB · 仅 5B 使用"),
    dict(key="node_gguf", group="wan14b", name="ComfyUI-GGUF 节点", root="comfy_dir",
         check=("custom_nodes/ComfyUI-GGUF",), expect=None,
         script="06-Wan2.2/安装Wan2.2.ps1",
         desc="GGUF 量化模型加载节点（city96）· 仅 A14B 需要"),
    dict(key="w_wan14b_t2v", group="wan14b", name="Wan 2.2 A14B T2V GGUF", root="comfy_dir",
         check=("models/unet/Wan2.2-T2V-A14B-HighNoise-Q4_K_M.gguf",
                "models/unet/Wan2.2-T2V-A14B-LowNoise-Q4_K_M.gguf"),
         expect=(9650090496, 9650090496),
         hf="QuantStack/Wan2.2-T2V-A14B-GGUF",
         hf_path=("HighNoise/Wan2.2-T2V-A14B-HighNoise-Q4_K_M.gguf",
                  "LowNoise/Wan2.2-T2V-A14B-LowNoise-Q4_K_M.gguf"),
         sha256=("e0c490c6e316fd91ff52034e4ca66b825717e33ff11624585c0ccfcb5d410c59",
                 "091a5bae02e14aa016bc9b10a7892efda4c629346b81c5dcebbe30ea2ac8923a"),
         script="", desc="QuantStack · Q4_K_M 双专家 · 2×9.65 GB"),
    dict(key="w_wan14b_i2v", group="wan14b", name="Wan 2.2 A14B I2V GGUF", root="comfy_dir",
         check=("models/unet/Wan2.2-I2V-A14B-HighNoise-Q4_K_M.gguf",
                "models/unet/Wan2.2-I2V-A14B-LowNoise-Q4_K_M.gguf"),
         expect=(9651728896, 9651728896),
         hf="QuantStack/Wan2.2-I2V-A14B-GGUF",
         hf_path=("HighNoise/Wan2.2-I2V-A14B-HighNoise-Q4_K_M.gguf",
                  "LowNoise/Wan2.2-I2V-A14B-LowNoise-Q4_K_M.gguf"),
         sha256=("836250abfaa3411694e2c9cf3a0cc18265329d5156d81aa116d5366b0f8f02e7",
                 "e2f98d834af009d035c6b0918268f2eba0aa8a63025ce942277e2384d40b0866"),
         script="", desc="QuantStack · Q4_K_M 双专家 · 2×9.65 GB"),
    dict(key="w_wan14b_vae", group="wan14b", name="Wan 2.1 VAE", root="comfy_dir",
         check=("models/vae/wan_2.1_vae.safetensors",),
         expect=253815318, hf="Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
         hf_path="split_files/vae/wan_2.1_vae.safetensors",
         sha256=("2fc39d31359a4b0a64f55876d8ff7fa8d780956ae2cb13463b0223e15148976b",),
         script="", desc="Wan 2.1 VAE · 0.25 GB · A14B 专用"),
    dict(key="w_wan14b_lora", group="wan14b", name="Wan 2.2 4 步加速 LoRA", root="comfy_dir",
         check=("models/loras/wan2.2_t2v_lightx2v_4steps_lora_v1.1_high_noise.safetensors",
                "models/loras/wan2.2_t2v_lightx2v_4steps_lora_v1.1_low_noise.safetensors",
                "models/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors",
                "models/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors"),
         expect=(1226977424, 1226977424, 1226977424, 1226977424),
         hf="Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
         hf_path=("split_files/loras/wan2.2_t2v_lightx2v_4steps_lora_v1.1_high_noise.safetensors",
                  "split_files/loras/wan2.2_t2v_lightx2v_4steps_lora_v1.1_low_noise.safetensors",
                  "split_files/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors",
                  "split_files/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors"),
         sha256=("698321cb86bd30c4af06c9b84e656a1048c8cb54e06d50694536fb5de37fde41",
                 "ec95216e614b3c132c11bfb387b11feedf62163150ccc9068bca8a189771e75a",
                 "d176c808d6fc461999b68e321efcb7501b20b8c3797523ed0df14f7d1deff11e",
                 "024f21de095bc8fad9809ded3e9e49a2e170dcf27075da8145ba7d60d8aab7f9"),
         script="", desc="lightx2v 4steps v1/v1.1 · T2V/I2V 各高/低噪声 · 4.91 GB"),

    # ---------- 方案七：LTX-2.5（22B 蒸馏；HF 权重需登录并同意许可后手动下载） ----------
    # 文件大小取自 HuggingFace API（2026-12-27 实测）。gated 仓库无法无 token 拉取，
    # 也拿不到 LFS sha256，故设 manual=True：清单只做本地就绪检查，不显示「下载」按钮。
    dict(key="w_ltx_dit", group="ltx25", name="LTX-2.5 扩散模型", root="comfy_dir",
         check=("models/diffusion_models/ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors",),
         expect=21504034224, hf="Lightricks/LTX-2.5",
         hf_path="diffusion_models/ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors",
         manual=True, script="",
         desc="Lightricks/LTX-2.5 · 21.50 GB · 需先申请 HF 访问并手动放到 models/diffusion_models/"),
    dict(key="w_ltx_te", group="ltx25", name="LTX-2.5 文本编码器", root="comfy_dir",
         check=("models/text_encoders/gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors",),
         expect=15372969374, hf="Lightricks/LTX-2.5",
         hf_path="text_encoders/gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors",
         manual=True, script="",
         desc="Gemma4 12B + 投影 · 15.37 GB · 需手动放到 models/text_encoders/"),
    dict(key="w_ltx_vae", group="ltx25", name="LTX-2.5 视频/音频 VAE", root="comfy_dir",
         check=("models/vae/ltx-2.5-video-vae-bf16.safetensors",
                "models/vae/ltx-2.5-video-vae-conv-bf16.safetensors",
                "models/vae/ltx-2.5-audio-vae-bf16.safetensors"),
         expect=(1472223346, 1452269922, 364866540), hf="Lightricks/LTX-2.5",
         hf_path=("vae/ltx-2.5-video-vae-bf16.safetensors",
                  "vae/ltx-2.5-video-vae-conv-bf16.safetensors",
                  "vae/ltx-2.5-audio-vae-bf16.safetensors"),
         manual=True, script="",
         desc="视频 VAE（16G 用 bf16 / 12G 用 conv）+ 音频 VAE · 3.29 GB · 需手动放到 models/vae/"),
    dict(key="w_ltx_upscaler", group="ltx25", name="LTX-2.5 潜变量上采样", root="comfy_dir",
         check=("models/latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors",),
         expect=995778752, hf="Lightricks/LTX-2.5",
         hf_path="latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors",
         manual=True, script="",
         desc="空间潜变量 2× 上采样 · 1.00 GB · 需手动放到 models/latent_upscale_models/"),

    # ---------- 图片公共：Kandinsky 4B 与 Z-Image 共用 FLUX VAE ----------
    dict(key="w_image_vae", group="image_common", name="图片共用 VAE", root="comfy_dir",
         check=("models/vae/ae.safetensors",),
         expect=335304388, hf="Comfy-Org/z_image_turbo",
         hf_path="split_files/vae/ae.safetensors",
         sha256=("afc8e28272cd15db3919bacdb6918ce9c1ed22e96cb12c4d5ed0fba823529e38",),
         script="", desc="Comfy-Org/z_image_turbo · 0.34 GB · 与 Kandinsky 4B 共用"),

    # ---------- 图片超分：Kandinsky ImageSR 2.0（Flash 2B / 4B INT8） ----------
    dict(key="node_kandinsky", group="image_upscale", name="Kandinsky 节点", root="comfy_dir",
         check=("custom_nodes/kandinsky-imagesr",), expect=None,
         script="05-KandinskyImageSR/安装KandinskyImageSR.ps1",
         install_bytes=300 * 1024 * 1024,
         desc="官方自定义节点（kandinskylab，支持 Flash 2B；4B 也可走 0.50 原生节点）"),
    dict(key="w_kandinsky_flash", group="image_upscale", name="Kandinsky Flash 2B 权重",
         root="comfy_dir",
         check=("models/diffusion_models/Kandinsky-ImageSR-2.0-Flash-INT8-ConvRot.safetensors",),
         expect=2077009336, hf="kandinskylab/Kandinsky-ImageSR-2.0-Flash-INT8-ConvRot",
         hf_path="Kandinsky-ImageSR-2.0-Flash-INT8-ConvRot.safetensors",
         sha256=("8f40eb1821cf3391f54a688fa955c701d06cd577b27ac5b191636b6bd85f38d9",),
         script="", desc="Kandinsky-ImageSR-2.0-Flash-INT8-ConvRot · 2.08 GB"),
    dict(key="w_kandinsky_flash_cfg", group="image_upscale", name="Kandinsky Flash 配置包",
         root="comfy_dir",
         check=("models/Kandinsky-ImageSR-2.0-Flash/model_index.json",
                "models/Kandinsky-ImageSR-2.0-Flash/transformer/config.json",
                "models/Kandinsky-ImageSR-2.0-Flash/vae/config.json",
                "models/Kandinsky-ImageSR-2.0-Flash/vae/diffusion_pytorch_model.safetensors"),
         expect=(477, 2346, 824, 167666902),
         hf="kandinskylab/Kandinsky-ImageSR-2.0-Flash",
         hf_path=("model_index.json", "transformer/config.json", "vae/config.json",
                  "vae/diffusion_pytorch_model.safetensors"),
         sha256=("30b0f0c5820935680b243b3b1e388cc57db06f2cfa2d41f091ebcb99b29bbab7",
                 "4e42214c8fc8bf9e7f6a394a28148d3a375089e03c7c1810d1b72ee8713e1837",
                 "d37d708148a6d63f00080f2e9ab67904de8a52cb75b2601b1ca9dbd3674850a1",
                 "f5b59a26851551b67ae1fe58d32e76486e1e812def4696a4bea97f16604d40a3"),
         script="", desc="Flash 自定义节点用的本地 Diffusers 配置 + VAE · 0.17 GB"),
    dict(key="w_kandinsky_4b", group="image_upscale", name="Kandinsky 4B 权重", root="comfy_dir",
         check=("models/diffusion_models/Kandinsky-ImageSR-2.0-INT8-ConvRot.safetensors",),
         expect=4002479920, hf="kandinskylab/Kandinsky-ImageSR-2.0-INT8-ConvRot",
         hf_path="Kandinsky-ImageSR-2.0-INT8-ConvRot.safetensors",
         sha256=("0235bdb16fa3c6c1169975b247f70f52127ceecae76b58399955a2172ddaf084",),
         script="", desc="Kandinsky-ImageSR-2.0-INT8-ConvRot · 4.00 GB · 需配「图片共用 VAE」"),

    # ---------- 图片生成：Z-Image Turbo INT8 ----------
    dict(key="w_zimage_dit", group="image_gen", name="Z-Image 扩散模型", root="comfy_dir",
         check=("models/diffusion_models/z_image_turbo_int8_convrot.safetensors",),
         expect=6201001296, hf="Comfy-Org/z_image_turbo",
         hf_path="split_files/diffusion_models/z_image_turbo_int8_convrot.safetensors",
         sha256=("be517ebd47c912a5626a588e1aeea43e6be4a43c0cdcd2b48a2a780d9f358635",),
         script="", desc="Comfy-Org/z_image_turbo · 6.20 GB · INT8 ConvRot"),
    dict(key="w_zimage_te", group="image_gen", name="Z-Image 文本编码器", root="comfy_dir",
         check=("models/text_encoders/qwen_3_4b_fp8_mixed.safetensors",),
         expect=5631994051, hf="Comfy-Org/z_image_turbo",
         hf_path="split_files/text_encoders/qwen_3_4b_fp8_mixed.safetensors",
         sha256=("72450b19758172c5a7273cf7de729d1c17e7f434a104a00167624cba94f68f15",),
         script="", desc="Comfy-Org/z_image_turbo · 5.63 GB · 需配「图片共用 VAE」"),
)


def has_installer(key):
    """供 UI 快速判断"是否可一键安装"。"""
    for it in DEPLOY_ITEMS:
        if it["key"] == key:
            return bool(it["script"])
    return False


def by_key(key):
    """按 key 取条目（UI 点「安装 / 下载」时用来查仓库与文件清单）。"""
    for it in DEPLOY_ITEMS:
        if it["key"] == key:
            return it
    return None


def group_of(key):
    """条目属于哪个分组（UI 卡片分栏用）。"""
    it = by_key(key)
    return it["group"] if it else "common"


def items_of(group):
    """取某一组的全部条目（按 DEPLOY_ITEMS 原顺序）。"""
    return [it for it in DEPLOY_ITEMS if it["group"] == group]


def expects_of(item):
    """把 expect 归一成"与 check 等长"的列表。None/整数/元组三种写法都吃。"""
    n = len(item["check"])
    exp = item.get("expect")
    if isinstance(exp, (list, tuple)):
        vals = list(exp) + [None] * (n - len(exp))
        return vals[:n]
    return [exp] * n


def sha256_of(item):
    """与 check 一一对应的 sha256 列表（没写就是 None）。下载完用它做完整性校验。"""
    n = len(item["check"])
    vals = item.get("sha256")
    if isinstance(vals, (list, tuple)):
        out = list(vals) + [None] * (n - len(vals))
        return out[:n]
    return [vals] * n


def hf_paths_of(item):
    """check 里的相对路径 → HF 仓库内路径。

    优先用条目的 `hf_path`（显式覆盖，字符串或与 check 等长的列表）；没写才按
    「去掉 models/ 前缀」推导。推导只对"仓库目录 == models 子目录"的仓库成立（H3 是），
    SeedVR2 的权重在仓库**根目录**、本地却在 models/SEEDVR2/ 下，必须显式写 hf_path，
    否则单文件下载会 404（2026-10-30 用 --remote 对账时才发现）。
    """
    override = item.get("hf_path")
    if override:
        return [override] if isinstance(override, str) else list(override)
    out = []
    for rel in item["check"]:
        rel = rel.replace("\\", "/")
        out.append(rel[len("models/"):] if rel.startswith("models/") else rel)
    return out
