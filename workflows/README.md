# workflows · 图形界面工作流

> 拖进 ComfyUI 网页即用：节点、连线、参数全部自动还原，不用手动搭图。
> 这些文件是**配置**不是脚本，配合 `00-ComfyUI底座\启动ComfyUI.ps1` 使用。
> 本机（4070 SUPER 12G）当前各模型可用状态、实测结果与逐项操作清单见 [docs/工作流使用清单.md](../docs/工作流使用清单.md)（2026-12-29 核对）。
> 日常选流程、先改哪几项、逐份说明速查见 [docs/常用工作流速查清单.md](../docs/常用工作流速查清单.md)；库内每份 UI 工作流加载后，说明节点第一节即 `⚡ 先改这里（常用修改项）`。
> **内置预设**：本目录共跟踪 24 份 UI 预设。10 份位于模型子目录（Kandinsky 2、LTX-2.5 12G 3、Wan2.2 4、Z-Image 1）；另 14 份（FlashVSR 5、SeedVR2 7、MiniMax 2）直接放在 `workflows/` 根目录，避免与子目录里的同名 API 图冲突。启动器部署/恢复时按文件名前缀自动同步到 `workflow-library/<模型>/`。
> **云端同步**：启动器 v1.17.0 起会自动检查 GitHub `main` 的 [preset-index.json](preset-index.json)，只下载新增/变更的 UI 预设并校验 sha256；工作流卡可点「同步预设」手动触发。新增或修改 UI 工作流后请运行 `python tools/update_workflow_index.py` 更新索引，单测会校验索引与文件一致。

---

## 怎么用（三步）

```powershell
# 1. 起服务（会自动开浏览器）
powershell -ExecutionPolicy Bypass -File .\00-ComfyUI底座\启动ComfyUI.ps1
```

2. 打开 <http://127.0.0.1:8188>
3. **把本目录下的 `.json` 直接拖进网页** → 节点自动铺开 → 改素材路径 → 点 Run

**跑完记得 Ctrl+S 保存**，存进 ComfyUI 侧边栏的 Workflows 列表，以后点一下就打开。

---

## 清单

> **命名规则**：`<引擎>-<效果>-<档位>.json` —— 文件名直接说明用哪个模型、出什么效果。
> 历史工作流按 **RTX 4070 SUPER 12G** 调好参数；LTX-2.5 按 `12G/`、`16G/` 子目录分档，启动器按顶栏显存档位只同步对应一份。16G / 24G 卡跑旧工作流要改见下面「档位换算」。

### FlashVSR · 倍率型放大（输出 = 输入 × scale）

| 文件 | 档位 | 适用素材 |
|---|---|---|
| [FlashVSR/FlashVSR-放大2x-有声素材.json](FlashVSR/FlashVSR-放大2x-有声素材.json) | `tiny-long` / 2× / `tiled_vae` 开 | **有音轨**的素材，产物带原声 |
| [FlashVSR/FlashVSR-放大2x-无音轨素材.json](FlashVSR/FlashVSR-放大2x-无音轨素材.json) | `tiny-long` / 2× / `tiled_vae` 开 | **无音轨**的素材（断开了音频连线）|
| [FlashVSR/FlashVSR-长视频2x-自动分段.json](FlashVSR/FlashVSR-长视频2x-自动分段.json) | 单节点 `WBLongVideoUpscale`，cap 141 帧自动分段 + ffmpeg 无损拼接 | **长视频**（几十分钟级）；整段进内存会崩，这个按段跑。节点自带 `video` 绝对路径输入，启动器会像 `VHS_LoadVideoPath` 一样把所选素材换进去；节点自己写成品，不需要保存节点 |

> **侧边栏实际可用的是 UI 版**（`workflow-library\FlashVSR\` 共 5 份，均带可见说明节点）：`放大2x-提速`（无音轨）、`放大2x-提速-有声`（音频线已接通，输入素材必须有音轨）、`放大3x-无音轨`、`放大4x-画质优先`、`长视频2x-自动分段`。上表源目录里的 3 份是 API 格式，供脚本调用。

### SeedVR2 · 目标分辨率型放大（指定短边像素，自动保持宽高比）

| 文件 | 档位差异 | 适用 |
|---|---|---|
| [SeedVR2/SeedVR2-放大1080p-标准.json](SeedVR2/SeedVR2-放大1080p-标准.json) | 3B FP8 / `blocks_to_swap` 24 / batch 21 / `swap_io_components` 开 | 常规档，统一出 1080p |
| [SeedVR2/SeedVR2-放大1080p-省显存.json](SeedVR2/SeedVR2-放大1080p-省显存.json) | `blocks_to_swap` 16 + **DiT 缓存开** / batch 5 / **关 VAE 分块解码** | **12G 最稳的档**，标准档跑不动时 |
| [SeedVR2/SeedVR2-放大1080p-快速预览.json](SeedVR2/SeedVR2-放大1080p-快速预览.json) | batch 9 / tile overlap 64 | 出活快，先看效果再决定 |
| [SeedVR2/SeedVR2-放大1080p-画质修复.json](SeedVR2/SeedVR2-放大1080p-画质修复.json) | `max_resolution` 1920 + overlap 1 + `enable_debug` 开 + TorchCompile 节点 | 低画质源修复向 |
| [SeedVR2/SeedVR2-放大2160p-4K极致.json](SeedVR2/SeedVR2-放大2160p-4K极致.json) | 短边 **2160（4K）**，其余同标准档 | 冲 4K；显存占用高、最慢 |
| [SeedVR2/SeedVR2-放大HD-官方示例.json](SeedVR2/SeedVR2-放大HD-官方示例.json) | 插件官方示例（3B **FP16** / bts 32 / 官方 7 节点写法）| 参考 / 基线 |
> 另有 [`SeedVR2-画布原件/`](SeedVR2-画布原件/) 收了 2 份从 `seedvr2-local-deploy` 并入的 **UI 格式工作流**（`seedvr2_upscale_1080p.json` / `seedvr2_fast_res1024_batch9.json`），是 ComfyUI 节点导出的画布原件，与上表档位一一对应。**日常推送执行用 API 图；只有需要往画布里拖现成节点图时用原件**——原件不手写维护 `widgets_values`。
>
> **侧边栏 UI 版**（`workflow-library\SeedVR2\` 共 7 份，均带可见说明节点）：省显存、标准、快速预览、画质修复、不卸VAE、HD-官方示例（已适配本机 FP8 3B）、以及新增的 `SeedVR2-放大2160p-4K极致.json`（UI 版，参数按源 API 同步，12G 未实测，建议 16G 再试）。


### MiniMax H3 · 生成型（不是放大，是「造」视频）

| 文件 | 效果 | 输入 | 适用 |
|---|---|---|---|
| [MiniMax/MiniMax-H3-文生视频T2V.json](MiniMax/MiniMax-H3-文生视频T2V.json) | 提示词 → 视频 | 纯文本 | 没素材，直接生成 |
| [MiniMax/MiniMax-H3-图生视频I2V.json](MiniMax/MiniMax-H3-图生视频I2V.json) | 首帧图 → 视频 | 1 张图 | 有参考首帧 |

> **两份是同一张图的两种模式**：I2V 比 T2V 多一个 `LoadImage` 节点接进子图实例的
> `first_frame`（不接 = 文生视频，接上 = 图生视频，内部 `ComfySwitchNode` 自动切）。
>
> 这些是 API 格式图，供脚本执行；启动器 v1.8.0 起不再推送，只负责列出并打开
> ComfyUI 工作流目录里可打开的 UI 格式图，运行统一在 ComfyUI 左下角「工作流」里进行。

### 图片超分 / 图片生成（UI 格式，2026-12-25 新增）

> 走 **ComfyUI v0.50.0**（`4B` 与 `Z-Image INT8` 是 0.50 官方模板；`Flash` 用官方自定义节点）。
> 依赖与权重在启动器「环境 → 查看并处理」里按「图片公共 / 图片超分 / 图片生成」三组安装、下载。

| 文件 | 模型 | 输入 → 输出 | 需要的部署项 |
|---|---|---|---|
| [Kandinsky/Kandinsky-ImageSR-2.0-Flash-4倍放大.json](Kandinsky/Kandinsky-ImageSR-2.0-Flash-4倍放大.json) | Flash 2B INT8 ConvRot（5.5 GiB 显存档）| 任意图片 → 4× | 图片公共 VAE + Kandinsky 节点 + Flash 权重 + Flash 配置包 |
| [Kandinsky/Kandinsky-ImageSR-2.0-4B-4倍放大.json](Kandinsky/Kandinsky-ImageSR-2.0-4B-4倍放大.json) | ImageSR 2.0 4B INT8 ConvRot（9.4 GiB 显存档）| 任意图片 → 4×（模板提供 x1/x2/x4）| 图片公共 VAE + Kandinsky 4B 权重（ComfyUI 原生节点，无需自定义节点）|
| [ZImage/Z-Image-Turbo-INT8-文生图.json](ZImage/Z-Image-Turbo-INT8-文生图.json) | Z-Image Turbo INT8 ConvRot | 文本 → 1024×1024 图片（8 步）| 图片公共 VAE + Z-Image 扩散模型 + 文本编码器 |

**图片工作流参数提示**

- **Flash 工作流**的加载节点已预填 `model = models/Kandinsky-ImageSR-2.0-Flash`、
  `transformer_weights = Kandinsky-ImageSR-2.0-Flash-INT8-ConvRot.safetensors`。
  前者要求 ComfyUI 的工作目录是 `C:\AI\ComfyUI`（启动器与 `启动ComfyUI.ps1` 都会设好）；
  若你从别的目录手动起 `python main.py`，把 `model` 改成绝对路径 `C:\AI\ComfyUI\models\Kandinsky-ImageSR-2.0-Flash`。
- **4B 工作流**出自 ComfyUI 0.50 官方模板（内部是子图，双击可展开），
  模型用 `Kandinsky-ImageSR-2.0-INT8-ConvRot.safetensors`，VAE 用 `models/vae/ae.safetensors`。
- **Z-Image** 的提示词默认是一段英文人像示例，换成中文也可以；`Steps = 8`、`CFG = 1` 不要调高。
- 图片模型在 12GB 显存上跑 4K 放大时建议先试 **Flash 2B**；4B 更慢、更吃显存，但细节与纹理更稳。

### Wan 2.2 · 本地生成型（2026-12-27 新增，UI 格式）

> 走 ComfyUI 原生节点：`5B` 直接用官方模板；`A14B` 用 `Q4_K_M GGUF + 4 步 lightx2v LoRA`（需 `ComfyUI-GGUF` 节点，由 `06-Wan2.2\安装Wan2.2.ps1` 安装）。
> 权重在启动器「环境 → 查看并处理」按「Wan 2.2 公共 / Wan 2.2 5B / Wan 2.2 A14B」三组下载。

| 文件 | 模型 | 输入 → 输出 | 12G 默认档 |
|---|---|---|---|
| [Wan2.2/Wan2.2-5B-文生视频T2V.json](Wan2.2/Wan2.2-5B-文生视频T2V.json) | TI2V-5B FP16（Apache 2.0） | 文本 → 1280×704 / 24fps / 121 帧 ≈ 5 秒（无音频） | 20 步 / CFG 5 / uni_pc |
| [Wan2.2/Wan2.2-5B-图生视频I2V.json](Wan2.2/Wan2.2-5B-图生视频I2V.json) | TI2V-5B FP16 | 首帧图 + 文本 → 同上 | 已启用 LoadImage |
| [Wan2.2/Wan2.2-A14B-文生视频T2V.json](Wan2.2/Wan2.2-A14B-文生视频T2V.json) | A14B T2V Q4_K_M GGUF（双专家） | 文本 → 832×480 / 16fps / 81 帧 ≈ 5 秒（无音频） | 4 步 / CFG 1 / 两段采样 0→2→4 |
| [Wan2.2/Wan2.2-A14B-图生视频I2V.json](Wan2.2/Wan2.2-A14B-图生视频I2V.json) | A14B I2V Q4_K_M GGUF（双专家） | 首帧图 + 文本 → 同上 | 4 步 / CFG 1 |

**Wan 2.2 参数提示**

- **5B** 默认按官方模板 1280×704 / 20 步；12G 如果同时开了别的程序，可降到 960×544 / 121 帧，或把帧数改 81 更快。
- **A14B** 的 High / Low 两个专家会**依次**上卡，其它权重卸载到内存；本机 64GB 内存足够，但别同时开 H3 或其它大模型。
- A14B 默认 `Shift = 5.0`、4 步、CFG 1.0；想关闭 4 步加速（质量更稳但慢很多）时：两个 LoRA 强度改 0 或绕过，步数改 20、CFG 改 3.5、两段 split 改 10。
- 两个模型**都不带音频**；要原生音频/口型继续用 MiniMax H3 工作流。

### LTX-2.5 · 本地生成型（2026-12-27 新增，UI 格式，按显存档位分目录）

> 22B 蒸馏音视频模型，ComfyUI v0.50.0 原生节点，无需额外自定义节点。权重是 gated HF 仓库，启动器只做本地就绪检查（「需手动」），下载与放置见 [docs/LTX-2.5-使用指南.md](../docs/LTX-2.5-使用指南.md)。
> 源文件在 `workflows/LTX-2.5/12G/` 与 `workflows/LTX-2.5/16G/`，启动器按顶栏「显存档」只同步当前档位到 `workflow-library/LTX-2.5/`。

| 文件（两档同名） | 模型 | 输入 → 输出 | 12G 档 | 16G 档 |
|---|---|---|---|---|
| `LTX-2.5-T2V.json` | LTX-2.5 22B 蒸馏 int8 | 文本 → 5 秒 / 24fps（带音频） | 0.5MP（960×544）+ conv 视频 VAE | 0.9MP（1280×736）+ bf16 视频 VAE |
| `LTX-2.5-I2V.json` | 同上 | 首帧图 + 文本 → 同上 | 0.5MP + conv 视频 VAE | 0.9MP + bf16 视频 VAE |
| `LTX-2.5-FLF2V.json` | 同上 | 首帧 + 尾帧图 + 文本 → 同上 | 960×544 + conv 视频 VAE | 1280×720 + bf16 视频 VAE |

**LTX-2.5 参数提示**

- 提示词增强默认关闭；本仓库工作流已把增强分支指向主文本编码器，不依赖可选的 E2B 模型（`gemma4_e2b_it_int8_convrot.safetensors`）。
- 切换显存档位会覆盖同名目标工作流为对应预设；**手动改过的工作流不会被覆盖**，想换档请先删掉旧文件或另存。
- 官方标称 32GB+ 显存；12G / 16G 为社区低显存路线，本仓库未做 12G / 16G 实机出片，先短时长 / 低分辨率验证。
- 生成的是 480p / 720p 源片，想要高清交付再用 FlashVSR / SeedVR2 工作流超分；A14B 输出默认在 `E:\VideoUpscale\output\video\wan2.2_A14B_*`。

### 命名对照（2026-10-14 改名）

| 旧名 | 新名 |
|---|---|
| `FlashVSR/FlashVSR-12G-有声素材.json` | `FlashVSR/FlashVSR-放大2x-有声素材.json` |
| `FlashVSR/FlashVSR-12G-无音轨素材.json` | `FlashVSR/FlashVSR-放大2x-无音轨素材.json` |
| `SeedVR2/SeedVR2-12G-1080p.json` | `SeedVR2/SeedVR2-放大1080p-标准.json` |
| `SeedVR2/SeedVR2-极致-2160.json` | `SeedVR2/SeedVR2-放大2160p-4K极致.json` |
| `MiniMax/MiniMax-H3-T2V.json` | `MiniMax/MiniMax-H3-文生视频T2V.json` |
| `MiniMax/MiniMax-H3-I2V.json` | `MiniMax/MiniMax-H3-图生视频I2V.json` |
| `API导出/WB长视频放大.json` | `FlashVSR/FlashVSR-长视频2x-自动分段.json` |
| `API导出/seedvr2_12G_平衡版.json` | `SeedVR2/SeedVR2-放大1080p-省显存.json` |
| `API导出/seedvr2_fast_res1024_batch9.json` | `SeedVR2/SeedVR2-放大1080p-快速预览.json` |
| `API导出/seedvr2_修复版_1080p.json` | `SeedVR2/SeedVR2-放大1080p-画质修复.json` |
| `API导出/SeedVR2-HD视频放大-示例.json` | `SeedVR2/SeedVR2-放大HD-官方示例.json` |

原来那个 `API导出/` 目录已撤销：里面能用的档位都并进上面三个分类目录，
**3 份 FlashVSR 是 `ui_to_api` 转换器的残次品**（`VHS_VideoCombine` 缺必填输入
`images`，直接 POST /prompt 会被拒），另有 2 份与 1080p 标准档重叠 —— 这 5 份
已于 2026-12-04 删除（原在本地 `workflows/_弃用-工作流/`，gitignore 未入库），
需要时从 git 历史或备份取回。

---

## 为什么多数视频给 API JSON、图片与 Wan 给 UI JSON（v1.10.0 起）

> 视频三类沿用 API JSON（下文解释）；**3 份图片工作流与 4 份 Wan 2.2 工作流**来自官方 UI 模板（带 `nodes` 数组），
> 启动器「恢复」/ 启动自动同步会按模型分文件夹同步到 `{deploy_root}\workflow-library\<模型>\`（ComfyUI 经目录联接读取，v1.10.3 起），直接在 ComfyUI 左下角「工作流」打开。

ComfyUI 前端源码（`comfyui_frontend_package/static/assets/settingStore-*.js`）里有这段判定：

```js
function isApiJson(e){ return De(e) && Object.values(e).every(e => e.class_type) }
function getDataFromJSON(e){
  ...
  if (isApiJson(e)) { t({prompt: e}); return }   // ← API 格式：自动还原成节点图
  t({workflow: e})
}
```

**只要 JSON 里每个节点都带 `class_type`，前端就认它是工作流并自动布局。** 这是本目录所有文件采用这种写法的原因。

相比之下，手写「UI 格式」要维护 `widgets_values` 数组的**严格顺序**，还要处理 `format` 下拉框联动出来的动态参数（选 `h264-mp4` 多出 `crf`，选 `nvenc_*` 变成 `bitrate` + `megabit`）——**写错不会报错，只会静默用默认值**，比手动连线更难发现。

---

## ⚠️ 两个 FlashVSR 版本别选错

`VHS_LoadVideoPath` 的 `audio` 输出是**惰性对象**，只有被下游引用时才会去提取（`videohelpersuite/utils.py` 的 `get_audio()`）。**源文件没有音频流时，ffmpeg 会报 `Output file does not contain any stream`，VHS 直接把 stderr 包成 Exception 抛出——它不做「无音轨」降级判断。**

| 你的素材 | 用哪个 | 产物 |
|---|---|---|
| 有 audio 流 | `FlashVSR-放大2x-有声素材.json` | 画面 + 原音轨 |
| 没有 audio 流 | `FlashVSR-放大2x-无音轨素材.json` | 只有画面（源本来就没声音，无损失）|

**选错的症状**：任务在**第一个节点**就 error，信息形如

```
VHS failed to extract audio from <你的文件>:
Output #0, f32le, to 'pipe:':
[out#0/f32le] Output file does not contain any stream
```

**先用 ffprobe 判断素材有没有音轨**：

```powershell
ffprobe -v error -show_entries stream=codec_type -of csv=p=0 "素材.mp4"
# 出现 audio 才算有音轨；只输出 video 就是无音轨
```

---

## 参数怎么改（页面里点）

### FlashVSR

| 参数 | 位置 | 说明 |
|---|---|---|
| `video` | Load Video (Path) | **完整路径**，如 `E:\VideoUpscale\input\a.mp4` |
| `frame_load_cap` | Load Video (Path) | `0` = 整片 |
| `model` | FlashVSR Ultra-Fast | 保持 `FlashVSR-v1.1` |
| `mode` | FlashVSR Ultra-Fast | 12G 用 `tiny-long`（16G 可试 `tiny`，24G 可 `full`）|
| `scale` | FlashVSR Ultra-Fast | **只能 2 / 3 / 4**，输出 = 输入 × scale |
| `tiled_vae` `tiled_dit` | FlashVSR Ultra-Fast | **12G 必须都开着**，关任一个就 OOM |
| `crf` | Video Combine | 质量，**建议 17**（见下）|

**输出分辨率 = 输入 × scale**（FlashVSR 没有「指定分辨率」参数）：

| 输入 | scale 2 | scale 3 | scale 4 |
|---|---|---|---|
| 1280×720 | 2560×1440 | 3840×2160（4K）| 5120×2880 |
| 1920×1080 | 3840×2160（4K）| 5760×3240 | — |
| 2048×1152 | 4096×2304 | 6144×3456 | — |
| 2560×1440 | 5120×2880 | — | — |

> 想要「指定目标分辨率」而不是倍数，那是**方案三 SeedVR2** 的 `resolution` 参数（指定短边像素，自动保持宽高比）。

### SeedVR2

| 参数 | 位置 | 12G 取值 |
|---|---|---|
| `model` | (Down)Load DiT Model | `seedvr2_ema_3b_fp8_e4m3fn.safetensors`（**别选 7B**）|
| `blocks_to_swap` | (Down)Load DiT Model | `24`（3B 上限 32）|
| `swap_io_components` | (Down)Load DiT Model | `true` —— GUI 里这个开关是独立的，**容易漏开** |
| `offload_device` | 两个 Load 节点 | `cpu` |
| `resolution` | Video Upscaler | 短边像素，如 `1080` |
| `batch_size` | Video Upscaler | **必须 4n+1**（1/5/9/13/17/21…），12G 建议 21 |
| `uniform_batch_size` | Video Upscaler | `true` |
| `color_correction` | Video Upscaler | `lab` |

> ⚠️ `SeedVR2 (Down)Load DiT Model` 的下拉框会列出注册表里**全部 10 个** DiT 模型（含 7B 与 GGUF），**与你本地有没有无关**。12G 卡误选 7B 会先自动下载十几 GB 再 OOM，**保持默认即可**。

### 档位换算（16G / 24G）

| 显卡 | FlashVSR `mode` | SeedVR2 档位 |
|---|---|---|
| 4070 Super 12G | `tiny-long` | 3B FP8 + `blocks_to_swap` 24 + VAE 分块 |
| 4070 Ti Super 16G | `tiny` | 3B FP16 + `blocks_to_swap` 16 |
| 4090 24G | `full` | 7B FP8(mixed) + `blocks_to_swap` 0 + torch.compile |

---

## 产物去哪

由 ComfyUI 的 `--output-directory` 决定。`启动ComfyUI.ps1` 默认把它设成 `common.ps1` 里的 `UPSCALE_IO\output`（即 `E:\VideoUpscale\output`），**和命令行脚本的落点一致**。

产物命名看 `Video Combine` 的 `filename_prefix`（默认 `upscaled/flashvsr`）：

```
E:\VideoUpscale\output\upscaled\flashvsr_00001.mp4          ← 只有画面
E:\VideoUpscale\output\upscaled\flashvsr_00001-audio.mp4    ← 带音轨的，一般用这个
```

> ⚠️ 连了音频线时 VHS 会同时写两个文件，**只有带 `-audio` 后缀的含音轨**，别拿错。没连音频线时只写一个。

**想换落点**：改 `启动ComfyUI.ps1 -OutputDirectory "D:\某处"`，或直接改 `common.ps1` 的 `UPSCALE_IO`。
⚠️ ComfyUI 有硬性校验，**产物必须落在 output 根目录之内**，写绝对路径或 `..` 会被拒绝：
`Saving image outside the output folder is not allowed.`

---

## `crf` 该填多少（实测）

`h264-mp4` 格式默认 `crf=19`。实测（4K 素材二次编码对照）：

| crf | 文件大小 | 相对 19 |
|---|---|---|
| 17 | +31.9% | |
| 19 | 基准（VHS 默认）| |
| 23 | −45.6% | |

规律：**crf 每 +2，文件小约 21%；每 +6，约减半**。

**但建议填 17 而不是默认的 19** —— 因为就你那份 4K 任务而言，**编码只占 43 秒 / 总 2506 秒 = 1.7%**。多花几秒编码时间换回花 40 分钟推理出来的细节，这笔账很划算。

| crf | 用途 |
|---|---|
| 15 | 交付母版 / 还要二次剪辑 |
| **17** | **推荐** |
| 19 | 默认值，能用但白瞎了前面的算力 |
| 23 | 预览 / 存草稿 |

另可把 `pix_fmt` 设为 `yuv420p10le`（10bit），缓解渐变区域色带，代价是文件再大一点。

---

## 实测性能（RTX 4070 SUPER 12G）

| 配置 | 输出 | 每帧耗时 | 6 秒 24fps 素材（143 帧）|
|---|---|---|---|
| FlashVSR `tiny-long` scale 2 | 2560×1440 | **3.5 s/帧** | 约 9 分钟 |
| FlashVSR `tiny-long` scale 3 | 3840×2160 | **≈17 s/帧** | **41 分 46 秒**（实测）|

**⚠️ scale 的提升是超线性的**：2 → 3 面积只涨 2.25 倍，耗时涨约 **5 倍**（tile 数量与单 tile 窗口同时变大）。
开跑前按目标输出分辨率估时间，别只看"倍率"。

---

## 相关文档

- 图形界面连线表（想手动搭图时）：[../docs/使用指南.md](../docs/使用指南.md) 第五节
- 命令行批量放大：`../02-FlashVSR\批量放大.ps1`、`../03-SeedVR2\批量放大.ps1`
- 关键坑与约定：[../AGENTS.md](../AGENTS.md)
