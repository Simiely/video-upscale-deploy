# LTX-2.5 · 本地视频生成使用指南（12G / 16G 档位）

> LTX-2.5 是 Lightricks 的 22B 蒸馏音视频模型（T2V / I2V / FLF2V，原生音频）。
> 启动器 v1.16.0 起接入：顶部「显存档 12G / 16G」切换预设，工作流随档位自动同步。
> 官方标称 32GB+ 显存；12G / 16G 属于社区低显存路线，**尚未在本仓库做 12G / 16G 实机出片**，首次跑请先用短时长、低分辨率试。

## 一、先申请权重（gated 仓库，启动器不会自动下载）

HuggingFace 仓库：<https://huggingface.co/Lightricks/LTX-2.5>（`gated=auto`，需登录并同意许可；免费许可限制年营收 < 1000 万美元，商用前请自行核对）。

启动器「环境 → 查看并处理 → LTX-2.5」只做本地就绪检查，四项全部显示「就绪」即可。文件放置位置与大小：

| 部署项 | 放到 ComfyUI 的路径（`C:\AI\ComfyUI\` 下） | 大小 |
|---|---|---|
| 扩散模型 | `models\diffusion_models\ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors` | 21.50 GB |
| 文本编码器 | `models\text_encoders\gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors` | 15.37 GB |
| 视频 VAE（16G 用） | `models\vae\ltx-2.5-video-vae-bf16.safetensors` | 1.47 GB |
| 视频 VAE（12G 用） | `models\vae\ltx-2.5-video-vae-conv-bf16.safetensors` | 1.45 GB |
| 音频 VAE | `models\vae\ltx-2.5-audio-vae-bf16.safetensors` | 0.36 GB |
| 潜变量 2× 上采样 | `models\latent_upscale_models\ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors` | 1.00 GB |

合计约 **41.16 GB**（按 1 GB = 10⁹ 字节）。可选提示词增强模型 `gemma4_e2b_it_int8_convrot.safetensors` 不需要下载：本仓库工作流默认关闭提示词增强，并已把增强分支指向主文本编码器，不会在队列校验时报缺模型。

在其他机器 / 其他渠道下载后，把文件拷到上表对应目录即可；启动器部署清单按文件名和大小检查，不要求在本机下载。

## 二、两个显存档位

在启动器顶栏「显存档」点 `12G` 或 `16G`；首次启动若 `启动器配置.json` 没写档位，会按 `nvidia-smi` 自动识别（12GB 卡 → 12G，16GB 卡 → 16G）。从另一台机器拷来的配置与本机显存不一致时，启动只询问一次，选择「保持」后会记住。

| 档位 | 适用显卡 | T2V / I2V 分辨率 | FLF2V 分辨率 | 视频 VAE |
|---|---|---|---|---|
| `12G` | RTX 4070 SUPER 12GB 等 | 0.5MP（960×544） | 960×544 | `ltx-2.5-video-vae-conv-bf16` |
| `16G` | RTX 4070 Ti SUPER 16GB 等 | 0.9MP（1280×736） | 1280×720 | `ltx-2.5-video-vae-bf16` |

- 两档默认 5 秒 / 24fps，提示词增强关闭；ComfyUI 启动参数保持原保守值（`--reserve-vram 1`）。
- 切换档位会按当前档位同步 `workflow-library\LTX-2.5\` 下的 3 份工作流（T2V / I2V / FLF2V）；切换只在同一位置覆盖为对应预设，不会在 ComfyUI 里同时出现两套。**你在工作流里手动改过的文件不会被覆盖**（需要新预设时先删掉旧文件或另存）。

## 三、工作流与运行注意

- 代码：`workflows\LTX-2.5\12G\` / `16G\`，每档 `LTX-2.5-T2V.json`、`LTX-2.5-I2V.json`、`LTX-2.5-FLF2V.json`，源自 ComfyUI 官方模板（`Comfy-Org/workflow_templates`）。
- ComfyUI v0.50.0 已内置 LTX 节点，**不需要额外自定义节点**；启动器启动后工作流自动出现在 ComfyUI 左侧「工作流」列表。
- 12G 档是社区低显存路线（int8 权重 + 顺序卸载 + conv VAE + 0.5MP），官方没有承诺 12GB 可跑；如 OOM，先把时长降到 2–3 秒或分辨率再降一档，并关闭其他占显存的程序。
- 首次出片前建议确认启动器「环境 → 查看并处理」里 4 项 LTX-2.5 均已就绪，且磁盘剩余空间足够（权重约 41 GB，另需输出与临时空间）。
- 音频评价在社区存在分化（有干净音频，也有杂音 / 近无声个例）；本仓库未做音频实测，请按实际出片判断。

## 四、来源

- 官方模型页：<https://ltx.io/model/open-source>
- HuggingFace：<https://huggingface.co/Lightricks/LTX-2.5>（revision `69ecadd4932572caf956135d41cbcdbd697aa442`，`versions.json` 已锁）
- ComfyUI 官方教程：<https://docs.comfy.org/zh/tutorials/video/ltx/ltx-2-5>
- ComfyUI 官方工作流模板：<https://github.com/Comfy-Org/workflow_templates> `video_ltx2_5_t2v/i2v/flf2v.json`
- 社区 12GB 实测参考（非官方支持）：<https://dev.to/furkangozukara/ltx-25-in-comfyui-setup-vram-speed-audio-and-low-vram-runs-40ee>、<https://club.faxianai.com/t/4070-super-12gb-ltx-2-3/6428>