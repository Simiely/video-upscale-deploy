# video-upscale-deploy · 本地视频放大 / 图片超分与生成部署包 + 图形启动器

> 面向 RTX 4070 Super 12G / 4070 Ti Super 16G / RTX 4090 24G 三张显卡的**可执行**本地视频放大与图片方案。
> 环境用 PowerShell 装，日常用图形界面跑 —— 不需要写代码。

一套脚本，两种画质与速度的取舍：**日常批量用 FlashVSR，正式出片用 SeedVR2。**

本仓库装三件事：

| 组成部分 | 位置 | 干什么 |
|---|---|---|
| **部署包** | 根目录 `00-ComfyUI底座/` ~ `06-Wan2.2/` | **装环境**：底座、视频超分/修复、Wan 2.2 节点、图片模型、ffmpeg 体检，全是 PowerShell |
| **图形启动器** | [`launcher/`](launcher/) | **日常用**：一个窗口管住启动服务、打开工作流目录、部署自检与升级、实时看日志 |
| **视觉增强启动器** | [`04-VisualEnhancer/`](04-VisualEnhancer/) | **方案四**：下载 / 安装 / 启动 Merserk Visual Enhancer（非 ComfyUI） |
| **图片 / 视频生成方案** | 启动器「环境 → 查看并处理」 | **图片超分 / 生成与视频生成**（v1.20.0）：Kandinsky ImageSR Flash/4B、Z-Image Turbo、Wan 2.2 5B / A14B、LTX-2.5（12G/16G 档位，权重需手动放置），节点、权重、工作流都走启动器 |

> **v1.9.0 起两个仓库合并**：原先独立的 [`video-launcher`](https://github.com/Simiely/video-launcher) 仓库整体并入本仓库的 [`launcher/`](launcher/)。
> 从此工作流改名、路径调整只需改一处，不再需要两个仓库来回同步。

---

## 两套方案速览

| | 方案二 FlashVSR | 方案三 SeedVR2 |
|---|---|---|
| 技术路线 | 流式扩散超分（Wan2.1 底模） | 一步扩散视频修复（ByteDance） |
| 依赖 | ComfyUI + 自定义节点 | ComfyUI + 自定义节点（自带 CLI） |
| 画质 | 好，时序稳定不闪烁 | 最好，接近"重拍"效果 |
| 速度 | 扩散类里最快 | 最慢，数小时级 |
| 显存 | 6–16 GB 可调 | 3B FP8 权重约 3.4 GB 起 |
| 适合场景 | 真人短视频、直播切片精修 | 关键镜头、成片交付 |

### 三张卡怎么分配

按显存选主力方案与档位（`12g` / `16g` / `24g` 对应各方案 `-Mode` / `-Profile`）见 [docs/使用指南.md](docs/使用指南.md) 的「二、三张卡怎么分配」。

### 方案四：Merserk Visual Enhancer（非 ComfyUI，可选）

不装节点、不占 ComfyUI 环境，走 DLSS 5 / DLSS SR / RTX VSR 的实时增强路线，与前两套互不干扰。
用法、模型限制与打包见 [04-VisualEnhancer/README.md](04-VisualEnhancer/README.md)。

## 环境要求

- Windows 10 / 11
- NVIDIA 显卡 + 较新驱动（方案二、三需要 CUDA）
- git、Python 3.12 或 3.13
- **ffmpeg（方案三需要）**：SeedVR2 的 CLI 只认 PATH 上的裸命令 `ffmpeg`，且要求是
  **支持 rawvideo + libx264/libx265 的完整构建**。推荐直接放到 `<UPSCALE_ROOT>\ffmpeg\bin\`
  并把该目录加进**用户级 PATH** —— 详见 [docs/使用指南.md](docs/使用指南.md) 常见问题第 8 条
- 磁盘：程序与模型放 SSD，素材与成品放机械盘，读写特性能对上

## 安装（按这个顺序做）

```powershell
# 0. 环境体检（只读，随时可重跑，不改任何东西）
powershell -ExecutionPolicy Bypass -File .\检查环境.ps1

# 1. ComfyUI 底座（视频三套与图片方案共用；v0.50.0 起支持 Kandinsky 4B，旧版可在启动器点「升级」）
powershell -ExecutionPolicy Bypass -File .\00-ComfyUI底座\安装ComfyUI.ps1

# 2. 方案二：FlashVSR
powershell -ExecutionPolicy Bypass -File .\02-FlashVSR\安装FlashVSR.ps1

# 3. 方案三：SeedVR2（不传 -Profile 时按显存自动选 12g / 16g / 24g）
powershell -ExecutionPolicy Bypass -File .\03-SeedVR2\安装SeedVR2.ps1
```

装完环境就能开图形界面，日常不必再碰命令行 —— 见下面「图形界面」一节。

### 版本管理（更新 / 卸载）

安装脚本默认装 `versions.json` 里**已验证**的版本；加 `-Latest` 才追远端最新，自检通过后自动回写。

```powershell
.\版本管理.ps1                  # 锁定版本 vs 实际安装版本
.\版本管理.ps1 -CheckRemote     # 顺便对比远端最新（联网）
.\版本管理.ps1 -Update flashvsr # 更新某个组件（comfyui/flashvsr/seedvr2/all）
.\版本管理.ps1 -Uninstall seedvr2
```

卸载也可以直接跑对应安装脚本加 `-Uninstall`；默认要输入 `DELETE` 二次确认，`-Yes` 跳过。

## 快速开始

```powershell
# 方案二：4090 上 4 倍
powershell -File .\02-FlashVSR\批量放大.ps1 -InputPath "E:\VideoUpscale\input" -Scale 4

# 方案三：按档位批量（不传 -Profile 时按显存自动选，直接用节点自带 CLI，不用先开 ComfyUI）
powershell -File .\03-SeedVR2\批量放大.ps1 -InputPath "E:\VideoUpscale\input"
```

### 图形界面（不用命令行）

**A. 用启动器（推荐，v1.9.0 起随仓库自带）**

```powershell
python .\launcher\视频方案启动器.py       # 源码直接跑（Windows + Python 3.12+）
# 或下载 Releases 里的 ComfyUI启动器.exe 双击
```

启动器会**自动认出自己所在的部署包**（`launcher/` 的上一级就是部署根），无需配置路径；一个窗口里就能
启动 / 停止 ComfyUI、打开工作流目录、跑部署自检、实时看日志。界面与打包见 [launcher/README.md](launcher/README.md)。

**B. 只用 PowerShell 脚本**

```powershell
powershell -ExecutionPolicy Bypass -File .\00-ComfyUI底座\启动ComfyUI.ps1
```

启动后把 [workflows/](workflows/) 里的 `.json` 直接拖进网页即可（节点与连线自动还原）。

**路径约定 / ComfyUI 输出落点 / 图形界面连线表**见 [docs/使用指南.md](docs/使用指南.md) 的「三、目录与路径约定」与「五、图形界面连线表」；改 `common.ps1` 顶部两个变量，所有脚本自动跟着走。

## 文档索引

| 文档 | 给谁看 | 内容 |
|---|---|---|
| [launcher/README.md](launcher/README.md) | 使用者 | 图形启动器：界面说明、改设置、启动自检、打包（含 tkinter 打包坑） |
| [04-VisualEnhancer/README.md](04-VisualEnhancer/README.md) | 使用者 | 方案四：VEHelper 用法、下载/续传链路、模型限制、打包与测试 |
| [docs/LTX-2.5-使用指南.md](docs/LTX-2.5-使用指南.md) | 使用者 | 方案七：LTX-2.5 gated 权重手动放置、12G/16G 档位与运行注意 |
| [docs/循环素材放大.md](docs/循环素材放大.md) | 使用者 | 循环素材专用：`02-FlashVSR\循环放大.ps1`（绕接+接缝融合+4K 超采样缩回 2560×1440/24fps 无缝循环） |
| [workflows/README.md](workflows/README.md) | 使用者 | 图形界面工作流：拖入即用、两个 FlashVSR 版本的区别、图片超分/生成工作流、参数速查、实测性能 |
| [docs/使用指南.md](docs/使用指南.md) | 命令行用户 | 执行顺序、每个步骤的作用、全部参数说明、显卡分配、图形界面连线表、常见问题、修订记录（图形启动器见 [launcher/README.md](launcher/README.md)） |
| [docs/目录结构.md](docs/目录结构.md) | 使用者 / 开发者 | 逐文件注释的完整目录树 |
| [docs/架构.md](docs/架构.md) | 开发者 | 组件职责、`common.ps1` 能力、两条批量通道、关键设计决策、性能基准 |
| [docs/问题记录/](docs/问题记录/) | 开发者 | 24 条踩坑，一坑一篇（编码 / 档位名 / 权重 / 编码器 / 代理…） |
| [docs/MiniMax-H3-使用指南.md](docs/MiniMax-H3-使用指南.md) · [16G 实测](docs/MiniMax-H3-实测-路线B-4070TiSuper16G.md) | H3 使用者 | 三路线对比 / 决策树 / 下载清单 / 参数 / 排错；16G 单机实测 3 分 13 秒/条 |
| [docs/MiniMax-H3-DEVELOPMENT.md](docs/MiniMax-H3-DEVELOPMENT.md) · [参考 4 份](docs/MiniMax-H3-参考/) | H3 开发者 | 8 条 H3 专属坑（加载被杀、int8 慢 3 倍、NVFP4、GGUF）；选型视频要点 / 逐字稿 / 风险 |
| [workflows/SeedVR2-画布原件/](workflows/SeedVR2-画布原件/) | 图形界面用户 | 2 份 UI 格式画布原件（原 `seedvr2-local-deploy`），拖进 ComfyUI 画布即用 |
| `docs/SeedVR2-AGENTS-历史快照.md` · `docs/MiniMax-H3-AGENTS-历史快照.md` | 追溯 | 两个已归档子仓的 AGENTS 原样快照（当时精确版本 / 约定 / 基线） |
| [AGENTS.md](AGENTS.md) | AI / 未来的你 | 技术栈精确版本、关键坑、约定、常用命令 |
| [DEVELOPMENT.md](DEVELOPMENT.md) | 开发者 | 项目概览、架构索引、关键问题索引（一坑一篇） |
| [CHANGELOG.md](CHANGELOG.md) · [docs/发版与版本.md](docs/发版与版本.md) | 所有人 / 维护者 | 版本变更记录；两条版本线、发版定号与唯一入口 |

## 参考来源

- FlashVSR：原模型 <https://github.com/OpenImagingLab/FlashVSR>，ComfyUI 节点 <https://github.com/lihaoyun6/ComfyUI-FlashVSR_Ultra_Fast>
- SeedVR2：原模型 <https://github.com/ByteDance-Seed/SeedVR>，ComfyUI 节点 <https://github.com/numz/ComfyUI-SeedVR2_VideoUpscaler>
- VideoHelperSuite：<https://github.com/Kosinkadink/ComfyUI-VideoHelperSuite>
- 权重仓库：`JunhaoZhuang/FlashVSR-v1.1`、`numz/SeedVR2_comfyUI`、`AInVFX/SeedVR2_comfyUI`、`kandinskylab/Kandinsky-ImageSR-2.0-Flash`、`kandinskylab/Kandinsky-ImageSR-2.0`、`Comfy-Org/z_image_turbo`、`Comfy-Org/Wan_2.2_ComfyUI_Repackaged`、`QuantStack/Wan2.2-T2V-A14B-GGUF`、`QuantStack/Wan2.2-I2V-A14B-GGUF`

## 说明

- 所有参数名、模型文件名、缩放倍数限制均以各项目**官方源码**为准，核对结果见 [docs/使用指南.md](docs/使用指南.md) 的「本次修订记录」。
- 本仓库只含部署脚本与文档，不含任何模型权重；权重由安装脚本从 HuggingFace 拉取。
- **检查分两层**：CI（`.github/workflows/repo-check.yml`）跑文档不变量、文字规范（`.ps1` BOM / index 行尾 / 四件套行数）、PowerShell 语法与 kit 锁；用例与打包在本地跑，`发版.py` 会自动跑两套、不过就中止。
- **体积口径**：全仓库按 **1 GB = 10⁹ 字节**（HuggingFace 口径）书写，启动器界面同口径。
  Windows 资源管理器显示的是 **GiB（2³⁰）**，同一个文件会小约 7% —— 例如 H3 扩散模型在这里写
  20.97 GB，资源管理器里是 19.53 GiB。看到「少了 1.4 GB」时先换算单位，不是下漏了。
