# CHANGELOG

本项目按「版本 = 可执行方案的可用快照」记录，每次改动追加一节。

> 根目录 `## vX.Y.Z` 是**仓库发版版本**（Git tag / Release / 整包 zip）；启动器版本（`APP_VER` / exe 资产名）独立递增。发版定号与唯一入口见 [docs/发版与版本.md](docs/发版与版本.md)。

---

## v1.22.0 · 2026-12-30

**新增循环素材放大：`02-FlashVSR\循环放大.ps1` + [docs/循环素材放大.md](docs/循环素材放大.md)。** 针对首尾相接的无缝循环素材：FlashVSR 直接放大接缝会跳变（实测接缝 1.70 vs 均值步长 0.23），本脚本用「绕接 + 头部双次渲染融合 + 4K 超采样缩回」把接缝压回正常波动量级。

- **脚本**：`02-FlashVSR\循环放大.ps1`（PowerShell 5.1）—— ① 重采样到 24fps 取整 N 帧（须被 4 整除，对齐 FlashVSR 内部 4 帧周期）② 末尾 24 帧 + 全部 N 帧 + 开头 24 帧绕接 ③ 复用 `批量放大.ps1`（tiny-long）2× 放大到 4K ④ 裁回中间 N 帧，头部 24 帧与第二遍渲染线性融合 ⑤ lanczos 缩回 2560×1440、crf 6 / bt709 / 无音轨 / faststart。支持 `-ReuseFlash` 复用 4K 中间件只重跑后处理；中文素材名的中间件目录改用 `job_<MD5 前 8 位>`（VHS_LoadVideoPath 不接受中文输入路径）。
- **实测（RTX 4070 Super 12G，5s 循环）**：古庙 0.41（约 1.9× 步长）、雨雾 0.48（2.2×）、金桂 0.41（1.7×），均与模型 4 帧周期自然波动同量级；海浪 / 微风拂面源本身非完美循环（源首尾差 ≈ 4× 步长），成片继承源接缝，已在文档写明。
- **文档**：新增 `docs/循环素材放大.md`（原理、用法、参数表、实测、限制）；补充特例：FlashVSR 会抹掉雨丝等细微纹理，模糊 / 雨雾素材可直接 lanczos 放大到 2560×1440/24fps（雨雾底片实测 11.9 MB / 接缝 1.4×）。
- **验证**：`tools/check_ps.ps1`、`tools/check_text.py`、`tools/repo-kit/check_repo.py` 通过；5 条素材成片均为 2560×1440 / 24fps / 120 帧 / 5.000s / 无音轨。

---

## v1.21.0 · 2026-12-29

**发版快照（仓库 v1.21.0 / 启动器 v1.17.0）。** 24 份常用 UI 预设完整入库并随部署自动铺设；启动器新增 GitHub 云端预设同步与工作流卡「同步预设」。

- **预设入库**：24 份 UI 预设纳入 `workflows/` 跟踪（10 份模型子目录 + 14 份根目录按文件名前缀映射，避免与同名 API 图冲突）；启动器部署/恢复时自动同步到 `workflow-library/<模型>/`；新增 `docs/常用工作流速查清单.md` 与 `workflows/preset-index.json`。
- **云端预设同步（启动器 v1.17.0）**：新增 `launcher/预设同步.py`，启动后等显存档位确定再后台请求 GitHub `main` 的 `workflows/preset-index.json`，只下载新增/变更的 UI JSON，校验 sha256 与 `nodes` 格式后原子写入；工作流卡新增「同步预设」手动触发；用户改过/删除的文件不覆盖、不复活；manifest v2 记录 `local`/`remote` 来源，本地旧包不会把远端更新降级；网络失败自动回退本地内置。
- **索引维护与守卫**：新增 `tools/update_workflow_index.py` 生成/校验 27 份 UI 预设索引；CI 与单测校验索引与文件一致；`部署资源.py` manifest v2 兼容旧 v1 数据。
- **验证**：真实联网从 GitHub 拉取 24/24 份到临时库逐字节一致、二次运行 0 下载；启动器单测全量通过（新增 11 个云端同步测试）；UI 冒烟（新增工作流卡两个按钮无裁切断言）、`check_text`、`check_repo` 通过；`发版.py` 干跑打包通过。

---

## v1.20.0 · 2026-12-27

**发版快照（仓库 v1.20.0 / 启动器 v1.16.0）。** 启动器新增显存档位（12G / 16G）与 LTX-2.5 视频生成接入，并完成 P0 架构收敛。

- **显存档位**：新增 `launcher/领域/档位.py`（纯规则）、`launcher/运行时/显存探测.py`（探测）与 `launcher/运行时/显存.py`（兼容门面）；启动时按 `nvidia-smi` 自动识别 12G / 16G（也可在 `启动器配置.json` 写 `vram_profile`），顶栏新增「显存档 12G / 16G」切换并立即生效；从另一台机器拷来的配置与本机显存不符时，启动时弹一次选择，记住「保持当前档」。当前档位只切换内置 LTX-2.5 工作流预设，ComfyUI 启动参数保持原保守值。
- **LTX-2.5 清单**：`部署清单.py` 扩至 34 项 / 11 组，新增 `ltx25` 4 项（扩散模型、文本编码器、视频/音频 VAE、潜变量上采样），因 `Lightricks/LTX-2.5` 为 gated 仓库，标为「需手动」——只做本地就绪检查，不显示下载按钮，说明里给出放置目录。
- **LTX-2.5 工作流**：`workflows/LTX-2.5/{12G,16G}/` 各 3 份 UI 图（T2V / I2V / FLF2V），源自 ComfyUI 官方模板；12G 用 0.5MP + `ltx-2.5-video-vae-conv-bf16`，16G 用 0.9MP + `ltx-2.5-video-vae-bf16`（FLF2V 12G 为 960×544，16G 为 1280×720）；提示词增强默认关闭，不依赖额外 E2B 模型。`部署资源.py` 按当前档位只同步对应子目录，目标路径剥掉档位层，切换时同一份文件更新为对应预设，不在 ComfyUI 里并排出现两套；用户改过的文件仍不被覆盖。
- **架构收敛（P0，按《The Pragmatic Programmer》第 2 版）**：新增纯规则包 `launcher/领域/档位.py`，探测拆分到 `launcher/运行时/显存探测.py`，`运行时/显存.py` 保留兼容门面；启动时显存探测改走 `JobRunner` 后台线程，不再阻塞首屏，结果回主线程后处理自动切档 / 跨机器提示，用户手动点档优先；分层守卫补充 `领域/` 纯规则约束，CI 新增 Windows `launcher-tests` 任务（`compileall` + 全量单测）。
- **版本锁与文档**：`versions.json` 增加 `Lightricks/LTX-2.5` revision；新增 `docs/LTX-2.5-使用指南.md`，更新 `workflows/README.md`、`launcher/README.md`、`docs/目录结构.md`。
- **验证**：启动器单测 215 个、pylint E 级 10.00/10、`check_text` / `check_ps` / `check_repo` 通过；UI 冒烟 34 行清单与异步探测断言通过；本机自动识别 12.0G → 12G 档，档位切换端到端验证（16G 预设写入、再切回 12G）。
- **未做**：LTX-2.5 权重需要 HF 登录并同意许可后手动下载（约 41.16 GB），本轮未下载、未做 12G/16G 实机出片。

---

## v1.19.0 · 2026-12-27

**发版快照（仓库 v1.19.0 / 启动器 v1.15.0）。** 新增本地视频生成方案 Wan 2.2：TI2V-5B（FP16，ComfyUI 原生节点）与 A14B（Q4_K_M GGUF + 4 步 lightx2v LoRA）。

- **部署清单**：`部署清单.py` 扩至 30 项 / 10 组，新增 `wan_common`（UMT5-XXL 文本编码器）、`wan5b`（5B DiT + Wan 2.2 VAE）、`wan14b`（T2V/I2V 高/低噪声 GGUF 共 4 个、Wan 2.1 VAE、4 个 4 步 LoRA）8 项，逐项含 HF 路径、大小与 sha256。
- **节点与版本锁**：新增 `06-Wan2.2/安装Wan2.2.ps1`，安装 `ComfyUI-GGUF`（锁定 commit `6ea2651e7df66d7585f6ffee804b20e92fb38b8a`）并做节点加载自检；`versions.json` 固化该节点与 3 个上游 HF 仓库（`Comfy-Org/Wan_2.2_ComfyUI_Repackaged`、`QuantStack/Wan2.2-T2V-A14B-GGUF`、`QuantStack/Wan2.2-I2V-A14B-GGUF`）。
- **工作流与模型目录**：新增 `workflows/Wan2.2/` 4 份 UI 工作流（5B T2V/I2V、A14B T2V/I2V）；`部署资源.py` 的 `MODEL_FOLDERS` 增加 `Wan2.2`，启动同步按模型分文件夹写入 `workflow-library/Wan2.2/`。
- **文档**：更新 `workflows/README.md`、`launcher/README.md`、`docs/目录结构.md`，补齐 Wan 2.2 部署、参数与显存提示。
- **验证**：单测 199 个、`check_text` / `check_ps` 通过；5B T2V/I2V 与默认 1280×704 / 121 帧实测出片（约 622 s，显存约 8 GB）；A14B 两套工作流完成节点/连线校验，4 个 GGUF 权重尚未下载完，未做 A14B 实机出片。

---

## v1.18.0 · 2026-12-25

**发版快照（仓库 v1.18.0 / 启动器 v1.14.0）。** 启动器主页面新增输出目录直达条：显示当前 `output_dir`，提供「打开输出目录」按钮，设置变更后路径同步刷新；目录不存在时弹窗提示并写入日志。

- **界面**：主页面「工作流 / 环境」与「运行日志」之间新增输出目录条；最小窗口 820×620 下按钮与日志区不被裁切。
- **验证**：单测 199 个、pylint E 级 10.00/10、`check_text` 通过；UI 冒烟与隔离 exe 启动通过。

---

## v1.17.1 · 2026-12-25

**发版快照（仓库 v1.17.1 / 启动器 v1.13.1）。** 修复在线更新替换后新 exe 立即退出并回滚：`apply()` 拉起替换脚本前剥离 PyInstaller 内部环境变量（`_PYI*`、`_MEIPASS*`），新增对应单测；端到端演练验证 v1.13.0 → v1.13.1 问题复现与修复，随后以 v1.13.2 演练包完成真实升级。

---

## v1.17.0 · 2026-12-25

**发版快照（仓库 v1.17.0 / 启动器 v1.13.0）。** 启动器新增在线更新：接入 `Simiely/app-releases` schema 2 清单，支持顶栏检查、静默提示、下载进度/取消、sha256 校验与退出替换/回滚。

- **在线更新客户端**：新增 `launcher/在线更新.py`、`launcher/controllers/update.py`、`launcher/更新卡.py`；顶栏增加「检查更新」，发现新版后显示「发现新版本 vX.Y.Z」，下载前确认、下载中可取消；只替换 `ComfyUI启动器.exe`，保留配置、日志、工作流与部署目录；替换失败自动回滚。
- **发布链路**：`launcher/发版.py` 增加启动器专用更新包 `ComfyUI-Launcher-vA.B.C.zip`（仅含 exe）与 `latest.json`（schema 2，`app=video-launcher`，含 `min_version`、size、sha256、国内镜像），资产回验后写入 `Simiely/app-releases/video-launcher/latest.json`；提供 `--manifest-only` 补救入口。
- **兼容与安全**：HTTPS 强制、应用标识/渠道校验、`min_version`/`rollout`/`revoked` 处理、zip-slip 与解压上限防护、单文件 exe 替换兼容引导父进程、验收失败回滚。
- **验证**：启动器单测 198 个、VEHelper 20 个用例、`pylint --enable=E` 10.00/10、`check_text` / `check_ps`、UI 冒烟（含更新入口与进度弹窗）与 exe 冒烟通过；最终以更高测试版本 v1.13.1 在隔离目录做端到端升级演练。

---

## v1.16.0 · 2026-12-25

**发版快照（仓库 v1.16.0 / 启动器 v1.12.0）。** 启动器 P0 稳定性修复 + A+ 收口：深色极简原生 Tk 单页、部署模块解耦、控制器路由、后台任务可关闭、空闲探测降耗、UI 细节与发布闭环。

- **界面减负**：保持深色直角原生 Tk 单页（顶栏 / 服务卡 / 工作流 + 环境双卡 / 运行日志），删除复杂装饰与旧导航；按钮、输入框、滚动区统一到 `ui/` 控件库；新增 `LinkButton` 让「清空」「修改 / 打开」可 Tab 聚焦，禁用态对比度与部署弹窗字号同步提升。
- **内核稳定性**：退出流程补齐 `JobRunner.shutdown()` 与子进程登记清理；服务操作去主线程阻塞；配置保存改为原子写入；下载代理按源分治并探测本地代理；部署卡移除全局 `CONFIG` 注入并改走 `DeployController.inventory()/sync_workflows()`。
- **模块减债**：从 `部署下载.py` 拆出 `部署资源.py`（清单探测 / 工作流库与同步 / 部署根解析），`部署下载.py` 收缩为下载、代理、磁盘与 ffmpeg 并保留兼容门面；两个文件无 D/E 级复杂度函数。
- **效率与资源**：服务停止且非本程序启动中时不再每 5 秒调用 `nvidia-smi`，运行时显存改由 `/system_stats` 提供；`ServiceController.probe_once` 减少空闲探测开销。
- **验证**：启动器 159 个 unittest、VEHelper 20 个用例、`pylint --enable=E` 10.00/10、`check_text` / `check_ps`、UI 冒烟（设置弹窗 + 部署清单 22 行）与 exe 冒烟通过；发版由 `launcher/发版.py` 产出 exe / 整包 zip / SHA256SUMS 并回验 digest。

---

## v1.15.0 · 2026-12-25

**发版快照（仓库 v1.15.0 / 启动器 v1.10.3）。** 收口自 v1.13.2 以来的未发版改动（含 v1.14.0 文档归档与启动器 v1.8.0–v1.10.3），本次重点：

- **启动器 v1.10.3**：工作流实体迁到 `workflow-library/<模型>/`（`FlashVSR` / `SeedVR2` / `MiniMax-H3` / `Kandinsky` / `Z-Image`），ComfyUI `user/default/workflows` 改为指向库的 Windows 目录联接；启动器递归扫描并显示库路径；`workflow_library_dir` 可经 `启动器配置.json` 覆盖。
- **底座与图片模型**：ComfyUI 底座锁 **v0.50.0**（`908b255d`）；部署清单扩到 22 项，新增底座版本门槛「待升级/升级」与 Kandinsky ImageSR、Z-Image Turbo 共 7 项。
- **修复**：GitHub 直连 443 超时自动回退 `ghproxy.net` → `gh-proxy.com`（v1.10.1）；「工作流目录总是失效」根因修复——清单仅判目录存在，启动自动同步内置模板并记 manifest，不覆盖用户改动、不碰同名原件、不复活用户删除项（v1.10.2）。
- **结构与界面**：启动器 v1.9.0 起收敛为单页（服务 / 工作流 / 环境 / 日志）；v1.10.0 起环境卡接入图片模型部署与底座升级。
- **验证**：CI 等价五项（repo-kit / check_text / check_ps / kit lock / 行尾）通过；启动器 134 个用例 + VEHelper 20 个用例通过；`pylint --enable=E` 10/10；UI / exe 冒烟通过（平均亮度 41.1 / 44.6，exe 无新增可见控制台窗口）；`verify_deploy.py` 本机就绪 17/22，缺 5 项为待下载图片模型。

---

## 仓库 · 2026-12-25 · 发版与版本约定文档化

- 新增 [docs/发版与版本.md](docs/发版与版本.md)：明确 `main` 为唯一活跃主线；仓库发版版本与启动器版本分两条独立编号线；写明下次发版定号、`发版.py --version ... --launcher ...` 唯一入口与门禁。
- 根/启动器 `AGENTS.md`、`README.md` 文档索引、`DEVELOPMENT.md`、`docs/目录结构.md`、`launcher/README.md` 同步指向该约定。
- 旧内容状态补齐：`docs/版本历史.md` 加「历史存档（不再维护）」横幅；`docs/交接-缺失下载部署.md` 去掉已过时的「当前为 145 个用例、15 项清单」表述。
- 分支清理：远程 9 个已合并旧分支与本地 10 个旧分支全部删除，仓库只保留 `main`；旧分支内容仍保留在 git 提交历史与已发布 tag 中可追溯。

---

## 仓库 · 2026-12-25 · 启动器 v1.10.3：工作流库按模型分文件夹 + ComfyUI 目录联接

- **布局**：工作流实体迁到 `C:\AI\video-upscale-deploy\workflow-library\<模型>\`，分 `FlashVSR` / `SeedVR2` / `MiniMax-H3` / `Kandinsky` / `Z-Image` 五个文件夹；`C:\AI\ComfyUI\user\default\workflows` 改为指向该库的 Windows 目录联接（junction），ComfyUI 照常读写
- **代码**：`运行时` 新增 `workflow_library_dir` / `workflow_display_dir`，`scan_workflows` 递归扫描；`部署下载` 新增 `ensure_workflow_dir`（缺目录时自动建库 + `mklink /J`）、内置同步保留模型子目录；工作流卡显示并打开库实体路径
- **本机迁移**：15 份 UI 工作流全部归位；12 份历史 `.bak-en` 移到 `_workflow-backups-20261026/`；`workflow-library/` 与备份目录加入 `.gitignore`
- **验证**：129 个 unittest、UI 冒烟通过；真实启动 ComfyUI 0.50.0 查询 `/userdata?dir=workflows&recurse=true&full_info=true` 返回 15 份（`FlashVSR/…` 等）；`verify_deploy.py` 工作流目录就绪（15 份 UI 图 / 5 个模型文件夹）；exe 重打包为 v1.10.3

## 仓库 · 2026-12-25 · 启动器 v1.10.2：根因修复「工作流目录总是失效」

- **根因**：部署清单把 ComfyUI 用户工作流目录当成部署产物，逐一比对仓库内置 UI 工作流；仓库每加工作流（如 Kandinsky / Z-Image）或用户重命名/删除，清单就变红「缺失」，只能手动恢复一次，所以反复出现
- **修复**：
  - 清单只检查 `user/default/workflows` 目录是否存在（存在即就绪），内置模板缺项仅作说明提示；
  - 启动器启动时自动同步内置 UI 工作流：manifest 记录铺入时源文件 sha256，只补新增 / 更新未被用户改过的模板，**不覆盖用户改过的文件、不碰用户同名原件、不复活用户删掉的内置件**；环境卡「恢复」可显式补回
  - `视频方案启动器.py` 启动 `_bootstrap` 接自动同步；`部署下载.py` 新增 `auto_sync_workflows` 与 manifest 逻辑
- **验证**：126 个 unittest（+5 条自动同步回归）、`check_text`、`repo-kit` 通过；本机启动同步补入 3 份新工作流（工作流目录 15 份 UI 图，清单就绪）；exe 重打包为 v1.10.2

## 仓库 · 2026-12-25 · 启动器 v1.10.1：修复底座升级时 GitHub 直连超时

- **现象**：启动器点「升级」后在 `[2/6] 拉取 ComfyUI 源码` 报错
  `fatal: unable to access 'https://github.com/comfyanonymous/ComfyUI.git/': Failed to connect to github.com:443 after 21070 ms`，ComfyUI 仍停在 v0.47.3，工作区未变
- **修复**：`common.ps1` 新增 `Get-GitUrlCandidates`，`Update-GitRepo`、`Install-ComfyNode` 首次 clone 与 `安装ComfyUI.ps1` 首次 clone
  均按 `github.com → ghproxy.net → gh-proxy.com` 依次尝试；镜像克隆后 origin 仍回写 GitHub 规范地址；
  `Update-GitRepo` 用显式 refspec 拉全部分支 + tag，任意锁定 commit 都能 checkout
- **验证**：临时空仓库实测 `Update-GitRepo` 拉到 `kandinsky-image-sr` 并 checkout `f811922`；启动器 v1.10.1 exe 已重打包并冒烟开窗

## 仓库 · 2026-12-25 · 启动器 v1.10.0：底座升级 + 图片超分 / 图片生成接入

- **ComfyUI 底座**：锁版本 `v0.47.3` → **`v0.50.0`**（`908b255d`；合入 Kandinsky ImageSR 2.0 原生节点 PR #18511）
- **启动器（v1.10.0）**：部署项新增可选 `version=(文件, 正则, 期望版本)` 门槛；`comfy_base` 检出 `v0.47.3` 时状态为「待升级」并给出「升级」按钮；
  `安装ComfyUI.ps1` 遇到已有目录且 commit 与 `versions.json` 不一致时先要求停服，再切到锁定 commit 并重跑 requirements（保留 PyTorch 约束）；
  部署清单 `GROUPS` 4 → **7 组**、`DEPLOY_ITEMS` 15 → **22 项**；`_size_text` / 状态颜色 / `verify_deploy` 同步支持「待升级」
- **图片超分 · Kandinsky ImageSR 2.0（新目录 `05-KandinskyImageSR/`）**：
  - 新增 `安装KandinskyImageSR.ps1`：装官方节点 `kandinskylab/kandinsky-image-sr`（`kandinsky-imagesr`，commit `f8119222`），
    运行时 wheel `kandinsky-image-sr 1.2.0`（从 ModelScope 下载并校验 sha256），升级 `diffusers 0.41.0` / `transformers 5.20.2` 并锁定 PyTorch 栈，冒烟测试节点导入
  - 权重（启动器「下载」按钮，ModelScope 优先 + sha256）：Flash 2B INT8 ConvRot（2.08 GB）、Flash 本地配置包（0.17 GB）、4B INT8 ConvRot（4.00 GB）
  - 工作流（UI 格式）：`workflows/Kandinsky/Kandinsky-ImageSR-2.0-Flash-4倍放大.json`（官方自定义节点示例改本地路径）、`Kandinsky-ImageSR-2.0-4B-4倍放大.json`（0.50 官方模板）
- **图片生成 · Z-Image Turbo INT8**：扩散模型 6.20 GB + 文本编码器 5.63 GB + 共用 `models/vae/ae.safetensors` 0.34 GB；
  工作流 `workflows/ZImage/Z-Image-Turbo-INT8-文生图.json`（0.50 官方模板）
- **暂未纳入**：FLUX 3 Image Klein（仓库 gated，需登录并同意 FLUX Kommunity License，待确认后再接）
- **验证**：122 个 unittest、`check_ps.ps1`、`check_text.py`、`repo-kit` 通过；
  `verify_deploy.py` 本机盘点 13/22（旧就绪项不变；`comfy_base` 正确显示「待升级 v0.47.3 → v0.50.0」；新增 9 项按预期提示缺失）
- **待本机实测**：实际底座升级、18.4 GB 图片权重下载、Kandinsky / Z-Image 出图由用户通过启动器点击执行后验收

## 仓库 · 2026-12-05 · 配套升级：ComfyUI v0.37.0 → v0.47.3

- **ComfyUI 底座**：`v0.37.0-25-g1568e6cf` → `v0.47.3`（`e99239bf`，479 个提交）；
  前端 `1.53.6` → `1.59.15`，`comfyui-workflow-templates` / `embedded-docs` / `comfy-kitchen` 随 requirements 更新
- **不动的部分**：PyTorch 仍是 `2.14.0+cu130`，Python 3.12.13、ffmpeg 9.0.1、FlashVSR（上游无更新）、
  SeedVR2（上游只有文档提交）、VideoHelperSuite（只差一个版本号提交）
- **Manager**：仍是 3.42。4.x 改为 pip 包 + `--enable-manager`，直接放 `custom_nodes` 会导入失败；
  3.42 在 0.47.3 下实测可加载，先用旧版，待安装脚本迁移到 pip 模式再升
- **验证**：6 个自定义节点全部导入成功；12 份 UI 工作流的节点类型全部存在；
  FlashVSR 2x（320×240 → 640×480）与 SeedVR2 1080p（→ 1440×1080）均端到端跑通；
  启动器环境检查 15/15
- **回滚点**：ComfyUI `1568e6cfd` / Manager `9c354fb2` / 前端 `1.53.6`；
  升级前 `versions.json` 备份在 `C:\Temp\versions-before-upgrade-20261205.json`

## 仓库 · 2026-12-05 · 启动器 v1.9.2：删除无入口控件与 HTTP 写入能力

- 删除 `NavItem` / `Dropdown` / `ChipRow` / `CheckBox` 四个已无入口的控件及导出（约 289 行）
- 删除 `http_post_json()` / `ps_quote()` 与部署卡只写不读的字段
- 界面不变；121 个 unittest、smoke_ui、gallery 自检全过

## 仓库 · 2026-12-05 · 启动器 v1.9.1：修复环境卡误报工作流目录缺失

- 部署仓库没有可铺的 UI 工作流时，改为检查 ComfyUI 工作流目录里已有多少份 UI 图
- 本机 12 份 UI 图 → 环境就绪 15 / 15，不再显示「待处理：工作流目录」
- 新增 2 条清单判定用例；121 个 unittest、smoke_ui 全过

## 仓库 · 2026-12-05 · 启动器 v1.9.0：收敛为单页启动器

- 单页布局：顶栏 → 服务卡 → 工作流卡 + 环境卡 → 运行日志；窗口 900×700，最小 820×620
- 删除批量任务整条链路（`controllers/tasks.py`、FlashVSR / SeedVR2 引擎卡与「开始批量任务」）
- 删除三引擎导航、引擎页、`ui/engine_forms.py`、`提示词.py`、工作流下拉 / 详情、内置 `WORKFLOWS`
- 保留：服务启停 / 重启 / 打开网页、工作流目录扫描与「打开工作流文件夹」、15 项部署检查、日志
- 设置收进右上角弹窗；工作流控制器只保留目录扫描与格式判断
- 119 个 unittest、smoke_ui 全过

## 仓库 · 2026-12-05 · 启动器 v1.8.2：恢复批量任务开始按钮

- FlashVSR / SeedVR2 引擎卡恢复「开始批量任务」按钮与倍数 / 短边参数
- 只跑本地 `批量放大.ps1`，不恢复任何推送；与 ComfyUI 工作流下拉互不影响
- 任务运行中按钮禁用，日志 / 进度条沿用原通道
- 133 个 unittest、smoke_ui 全过

## 仓库 · 2026-12-05 · 启动器 v1.8.1：去掉右栏工作流模块

- 删除右栏「选择 / 加载工作流」整卡；工作流只在引擎卡里选，下方显示节点数 / 扫描数量
- 「工作流文件夹」移到服务卡，与启动 / 打开网页 / 停止服务同排，任何引擎下都能点
- 删除「加载 .json」与「工作流选择在右栏」提示；切引擎自动恢复当前选中
- 133 个 unittest、smoke_ui 全过

## 仓库 · 2026-12-04 · 启动器 v1.8.0：去掉所有推送，只留工作流管理

- 删除推送 / 运行 / 队列 / 画布桥接全部代码与按钮；启动器不再提交 `/prompt`、不再转换工作流
- 工作流卡新增整行「打开工作流文件夹」：打开 ComfyUI 工作流目录，可直接把 json 拖进画布
- 部署「恢复」只铺 UI 格式工作流（画布能打开），不再加 `[API] ` 前缀；API 图不铺
- 本机工作流目录只保留 12 份可打开的 UI 图，16 份 API / 坏图移出备份
- 133 个 unittest 全过

## 仓库 · 2026-12-04 · 启动器 v1.7.14：推送=拖入，新增「推到画布」

- 引擎卡拆「推到画布」（只加载、不执行、不问素材）/「运行放大」（才涉及素材）
- 右栏改名：推送到画布 / 运行 / 加入队列；素材弹框只属于运行
- 实测：不选素材推到画布 → 桥接取到完整 UI 图，无 /prompt、无 400

## 仓库 · 2026-12-04 · 启动器 v1.7.13：素材失效时推送前弹选择框

- 扫描件工作流没选素材且图内路径不存在 → 推送前弹视频选择；不选就不推，避免必然 400
- 图内路径有效 → 不弹，原样推；选素材后 success 640×480，取消时零请求

## 仓库 · 2026-12-04 · 启动器 v1.7.12：推送回归“拖入即用”

- 没选素材时按图内路径原样推送，不再硬拦；路径失效只警告
- 选了素材才替换；结构问题（缺必填/断链/未装节点/子图）继续硬拦
- 预热文案改为「结构已就绪」；实测原样推失效图 400（与拖入后运行一致）、选素材 success

## 仓库 · 2026-12-04 · 启动器 v1.7.11：没选素材不再硬推图内旧路径

- 根因：素材框为空时原样推图，`VHS_LoadVideoPath` 的图内示例路径 → 400；`WBLongVideoUpscale` → 运行时找不到文件
- 需要素材的图在没选视频时：图内路径都存在才沿用，否则拦下并点名不可用路径
- `validate_prompt` 增加绝对路径素材存在性检查
- 真实复现：两份图没选素材均被拦下；选素材后长视频 / 有声素材都 success（640×480）

## 仓库 · 2026-12-04 · 启动器 v1.7.10：长视频单节点方案可推

- 推送前按 object_info 默认值补齐旧图缺失的必填输入（`keep_segments` 等），连线类必填仍点名
- `output_node` 标注的第三方输出节点不再被误判「没有保存节点」
- `WBLongVideoUpscale.video` 接入素材替换；真实推送 success，成品 640×480
- 工作流目录 28 份逐份预检 28 PASS / 0 FAIL；172 unittest 全过

## 仓库 · 2026-12-04 · 启动器 v1.7.9：修预检误伤 + VHS 老画布可推

- `COMFY_AUTOGROW_V3` 动态槽（`values.a`）不再被判「缺必填 values」，MiniMax T2V/I2V 恢复可推
- `widgets_values` 为字典的 VHS 老画布：部件值按名映射后仍补连线，`VHS_VideoCombine` 不再缺 `images`
- 本机 26 份工作流逐份预检：24 PASS，仅长视频单节点方案按设计拦下；老画布实测推送 success（640×480）

## 仓库 · 2026-12-04 · 启动器 v1.7.8：推送前预检（把 400 变成可读提示）

- 根因：`FlashVSR放大工作流-12G-画质优先.json` 等到 `VHS_VideoCombine` 缺 `images` 必填输入，ComfyUI 只回 400，界面看不出缺什么
- 新增 `validate_prompt()`：拉 `/object_info` 逐节点查缺必填输入、未知节点类型、连线指向不存在节点，推送前点名拦截
- `object_info` 按 URL 缓存 120s，不拖慢连续推送
- 清掉 ComfyUI `workflows/` 里 5 份 2026-10-10 旧副本（3 份缺 `images` 的残次品）
- 真实端到端：FlashVSR 2x 入队 success，产物 640×480；坏图被预检拦下。164 unittest 全过

## 仓库 · 2026-12-04 · 启动器 v1.7.7：修复部署卡「工作流目录缺失」误报

- 根因：画布原件（UI 格式）被当成待部署 API 图，要求 ComfyUI 存在 `[API] seedvr2_*.json`
- `SKIP_WORKFLOW_DIRS` 增加 `SeedVR2-画布原件`，部署卡恢复「就绪」
- 160 unittest 全过；`smoke_exe` PASS（v1.7.7）

## 仓库 · 2026-12-04 · 启动器 v1.7.6：推送守卫修正（T2V 放行）

- 「没有素材节点」不再一律拦下：有保存节点按文生视频直接推，连保存节点都没有才判残缺片段
- 159 unittest 全过；`smoke_exe` PASS（v1.7.6）

## 仓库 · 2026-12-04 · 启动器 v1.7.5：清单跟随引擎 + 子图自动换 API 版

- 工作流下拉按左侧导航过滤（内置看 engine，扫描看文件名；手动加载的始终可见）
- 切引擎后不属于新清单的选择自动清空
- 画布导出的子图实例（UUID 节点）自动改用 `workflows/` 下同名 API 版本，不再报"认不了的节点"
- 测试 157 例全过；`smoke_exe` PASS（v1.7.5）

## 仓库 · 2026-12-04 · 启动器 v1.7.4：修复工作流推送（支持原生 LoadVideo）

- 根因：8/18 份图用原生 `LoadVideo`（只认 input 目录文件名），旧代码认不出就沿用示例素材硬推
- 新增 `stage_video()`：推送前把素材放进 `ComfyUI/input`（硬链接优先），再填文件名
- 找不到可替换素材节点时直接拦下并说明支持类型，不再"假成功"
- 测试 153 例全过；`smoke_exe` PASS（v1.7.4）

## 仓库 · 2026-12-04 · 启动器 v1.7.3：参数回到卡片、输出目录可浏览

- 去掉高级弹窗：倍数 / 短边与输出目录直接摆在卡片里
- 输出目录带「浏览…」，选 ComfyUI output 下的目录自动转相对前缀，选别处只取目录名并提示
- 默认仍为「跟随」，手动改才覆盖工作流 JSON

## 仓库 · 2026-12-04 · 启动器 v1.7.2：「高级」改写工作流参数

- 高级不再暴露批量脚本的模式 / 编码 / 档位，改为直接改写工作流 JSON 的关键输入：
  FlashVSR `scale`、SeedVR2 `resolution`，外加输出子目录（`filename_prefix` 前缀）
- 所有项默认「跟随」，手动改才覆盖；留空 / 跟随完全不碰原图
- 新增 `工作流.apply_keys()` / `apply_output_dir()`，`push()` 支持 `overrides` / `out_dir`
- 验收：unittest 全过、`smoke_ui` 全过、打包后 `smoke_exe` PASS（窗口 v1.7.2）

## 仓库 · 2026-12-04 · 启动器 v1.7.1：引擎卡「工作流优先」

- FlashVSR / SeedVR2 卡片顶部新增**工作流下拉**，与右栏共用同一份清单
  （内置方案 + `workflows/` 目录扫描 + 手动加载的 .json），两边双向同步
- 「模式 / 放大倍数 / 编码格式」「档位 / 目标短边」收进「高级」折叠，默认收起；
  没选工作流时才走 `批量放大.ps1`，参数照旧生效
- 「运行放大」：选了工作流 → 直接推送它（素材自动替换首帧 / 视频路径，
  倍数与编码由 JSON 决定）；没选 → 保持原批量行为
- 文档：`launcher/README.md` 的界面图与上手步骤同步；`launcher/CHANGELOG.md` 记 v1.7.1
- 验收：145 个 unittest 全过、`smoke_ui` 全过、打包后 `smoke_exe` PASS（窗口 v1.7.1）

## 仓库 · 2026-12-04 · repo-kit 2.10.0 / 规范 3.0.0 升级 + 合规审计

- kit **2.9.0 → 2.10.0**，spec **2.1.4 → 3.0.0**。规范跨主版本落后时
  `check_spec` 报 `SPEC_OUTDATED`（ERROR），所以升级不是可选项：换上 2.10.0 的校验器，
  锁里的 `spec_version` 就必须是 3.0.0
- **安装器不能自更新**——它只把自己的哈希写进锁（`$files['tools/update-repo-kit.ps1']
  = Get-Sha256 $PSCommandPath`），从不覆盖自身。升级顺序：先从
  `knowledge-base/模板库/repo-kit/tools/` 手工拷一份覆盖，再跑
  `pwsh tools/update-repo-kit.ps1 -Source <kit源> -Profile link-only`；
  中间那次 `-Check` 报 `DRIFT tools/update-repo-kit.ps1` 属预期
- `schema/taxonomy.json` 的 `version` 同步为 2.10.0；仓库自有配置
  （`include` / `frontmatter_exempt` / `generated_files`）**未动**
- 2.10.0 的 pitfall v2（`symptoms` / `silence` / `scope` / `triggers` / `covers` /
  `legacy_ref`）与 5 个 `PITFALL_*` 校验对本仓零命中：link-only、`include` 为空、
  `pages=0`，升级当天零拦截
- 合规审计（对照单项目规范 3.0.0 与 REPO_STANDARD）修复：
  - **README 155 → 149 行**（§七阈值 150）：删掉与文档索引重复的「目录结构」小节、
    H3 四行文档并成两行
  - README 两处**事实错误**：踩坑「18 条」→ **22 条**；「没上 GitHub Actions」→
    CI 早在跑（`.github/workflows/repo-check.yml`，2026-11-19 接入）
  - **AGENTS.md 末尾悬空小节**：`## 启动器（launcher/）` 下只剩一句「以下接自……」，
    正文在 v1.7.0 收尾时删漏；改为指向 `@launcher/AGENTS.md`
  - **DEVELOPMENT.md 问题索引补 4 条**（16px 图标 / Temp 遮蔽标准库 / PyInstaller 父 PID /
    PrintWindow 全黑），18 → **22 条**，与 `docs/问题记录/` 对齐
  - **`docs/目录结构.md` 重写**：原树停在 18 条踩坑，缺 `docs/MiniMax-H3-*` 7 篇、
    `docs/版本历史.md`、`docs/交接-缺失下载部署.md`、`tools/`、`schema/`、`.github/`、
    `versions.json`、`版本管理.ps1`、`workflows/SeedVR2-画布原件/`；04 测试数 17 → 20
  - **`tools/check_text.py` 新增四件套行数断言**（README / AGENTS 150 行、
    DEVELOPMENT 200 行）：本仓 link-only 的 `include` 为空，repo-kit 只硬查 AGENTS，
    其余阈值此前靠人记——README 长到 155 行没人发现
  - **CI 覆盖补齐**：触发路径加 `**/*.ps1`、`**/*.py`、`.gitattributes`（此前改根目录
    `.ps1` 不触发任何检查）；新增 PowerShell 语法步骤 `check_ps.ps1`
    （规范要求自有机检必须进 CI，它此前只在 `发版.py` 里跑）
  - `docs/问题记录/index.md` 去掉写死的「规范 2.1.4」，改引 §七
- 验收：`REPO CHECK: PASS`、`check_text` 通过（门面 3 文件 0 违规）、
  `check_ps` 通过、`KIT LOCK: PASS (v2.10.0, spec=3.0.0, profile=link-only)`

## 仓库 · 2026-12-04 · 启动器 v1.7.0：三包拆分 + 应用图标

- `launcher/运行时.py`（1384 行 / 非空 1177）→ `launcher/运行时/` 包：基础 / 日志 / 配置 / 环境 / 进程 / 工作流；
  `__init__.py` 逐一再导出旧名字，`import 运行时 as rt` 与 `from 运行时 import x` 全部不变
- `launcher/ui_kit.py` → `launcher/ui/` 包（base / containers / controls / data / dialogs / engine_forms / theme / widgets）；
  `ui_kit.py` 只保留兼容门面；新增控件画廊
- 新增 `controllers/`（jobs / service / deploy / tasks / workflow）与 `state.py`；删除 `服务面板.py`，
  服务启停与批量任务分别交给 ServiceController / TaskController
- 新增应用图标 `assets/launcher-icon.svg` / `launcher.png` / `launcher.ico`（16–256 七档）；
  `ui/branding.py` 在建窗时设置标题栏 / 任务栏图标，`VideoLauncher.spec` 同时写入 exe 图标与 `datas`
- 知识库：新增 4 篇问题记录（16px 图标 / Temp 遮蔽标准库 / onefile 父 PID / PrintWindow 全黑），索引 18→22
- 性能（本机两次 13 轮冷进程采样，HEAD → 当前）：`import 运行时` +0.6~3.8ms；启动器完整 import +4~7ms；
  建窗完成 +15~17ms（约 +3~3.5%）；模块数 194→218。相对服务启动 / 模型加载的秒级耗时可忽略
- 验收：launcher 145 例、smoke_ui 13 项、verify_deploy 15/15、VisualEnhancer 20 例、
  check_text / repo-kit / check_ps 全过；截图内容区 `content bbox None`

## 仓库 · 2026-12-04 · 稳定性复审修复

- SeedVR2 批量放大拒绝「输入目录 == 输出目录」：CLI 会先写同名 `输入名.mp4` 再改名，同目录会覆盖源文件
- `_curl_download` 加 `-sS`（静默进度）与 2 小时硬超时；分段下载的 stderr 改 `DEVNULL`，修长下载把管道写满后挂死
- 批量脚本 `Move-Item` 改 `-ErrorAction Stop` 并计入失败；SeedVR2 目录模式校验输出 mtime；FlashVSR 只认视频扩展名
- HF 下载在大小未知时拒绝 0 字节文件；VE 下载复用前校验 zip 结构，解压遇到坏包自动删除
- 启动器：部署安装改 UTF-8 `-Command`，修中文日志乱码；`_object_info` / `svc_stop_queue` 移后台线程；日志每 tick 限 200 行
- 启动器：关窗时终止部署进程树；部署弹窗滚轮不再抢全局 `bind_all`；探测线程防重入；部署清单复用已扫描结果
- `versions.json` 改临时文件原子替换；`安装ComfyUI.ps1` 的完成提示不再被 `exit 0` 截断

## 仓库 · 2026-12-04 · 移除 Video2X 方案

- 删除 `01-Video2X/` 整个模块（安装 / 批量放大 / WinForms 界面三个脚本）
- `versions.json` 去掉 `video2x` 段；`版本管理.ps1` 的组件只剩 `comfyui / flashvsr / seedvr2 / all`
- `common.ps1` 去掉 `VIDEO2X_DIR`；`检查环境.ps1` 的体检项、显卡建议与下一步不再提 Video2X
- 启动器部署清单 16 → **15 项**、`GROUPS` 5 → **4 组**；`部署卡` 去掉只给 Video2X 用的 `size_hint` 分支
- 文档：README / 使用指南 / 架构 / 目录结构 / AGENTS / DEVELOPMENT 与两个 Video2X 问题记录页同步清理；
  CHANGELOG 与 `docs/版本历史.md` 的既有历史条目保留
- 本机 `C:\AI\Video2X` 一并卸载

## 仓库 · 2026-12-04 · 部署健壮性与版本锁

- 批量脚本失败 `exit 1`、成功 `exit 0`；启动器改取 `$LASTEXITCODE`，不再用 `$?` 判断
- FlashVSR 音轨三态：`Test-HasAudio` 支持「判断不了」，无音轨不再连 `audio`，探测失败要求 `-HasAudio` / `-NoAudio`
- 下载完整性：大小必须**精确相等**；HF 按 LFS SHA256、GitHub 按资产 digest 校验；Release 附 `SHA256SUMS`，上传后回验哈希
- 发版恢复 TLS 证书校验（去掉 `CERT_NONE`）
- SeedVR2 `-Profile auto`：按 `nvidia-smi` 总显存选 12g / 16g / 24g；探测失败要求显式指定
- 新增 `versions.json` + `版本管理.ps1`：默认装已验证版本，`-Latest` 追新并在自检通过后回写；安装脚本支持 `-Uninstall`
- PyTorch 栈按 CUDA 索引锁版本，并把实际安装版本写成 `constraints-torch.txt`，后续 pip 安装统一带 `-c`
- 发版前置门禁加入 `tools/check_ps.ps1`（PowerShell 语法），与 `check_text.py` 一起在 `发版.py` 里先跑
- 画质默认值（preset / crf / batch_size / resolution）保持不动，并加回归用例锁住，改之前必须先出基准
- 验收：启动器 78 例 + VEHelper 19 例通过，`tools/check_text.py` 通过，PS 5.1 全量解析通过

## 仓库 · 2026-11-19 · 拆 README / DEVELOPMENT 为「门面 + 子页」

- `README.md` 221 → **149 行**：逐文件目录树整段搬到 `docs/目录结构.md`（56 行，一字未删）；
  「三张卡怎么分配」与「路径约定 / 输出落点 / 连线表」改为指向 `docs/使用指南.md` 的二、三、五节 ——
  那三节本来就是同一份内容且更全（路径树还多出 `.venv/`、`custom_nodes/`、各权重体积），属**去重**；
  「方案四」压成 2 行 + 链接（详情在 `04-VisualEnhancer/README.md`）
- `DEVELOPMENT.md` 290 → **61 行**：架构正文连同性能基准搬到 `docs/架构.md`（81 行）；
  20 条坑改成真正的**一坑一篇** `docs/问题记录/<坑>.md`（原文件开头就自称「一坑一篇」，此前其实堆在一个文件里），
  本页只留标题 + TL;DR 的索引表
- 新增 `docs/问题记录/index.md`（标题 + TL;DR，可按需手翻）
- 搬到 `docs/问题记录/` 的页里，指向根目录的链接改写为 `../../AGENTS.md`；`docs/目录结构.md` 的树同步补上 docs/ 新成员
- 验收：`REPO CHECK: PASS (ERROR=0, WARN=0)`；行数自断言 README ≤150、DEVELOPMENT ≤200、AGENTS ≤150

## 仓库 · 2026-11-19 · 升级 repo-kit 2.9.0

- kit 2.8.0 → **2.9.0**；`schema/kit.lock.json` 重写（`spec_version` 2.1.3 → **2.1.4**）
- 新增能力：`AGENTS_TOO_LONG`（`AGENTS.md` > 150 行报 ERROR）。本仓 `AGENTS.md` 现 127 行，升级当天零拦截
- 2.8.1 起 `check_spec` 只比主/次版本，补丁差异（2.1.3↔2.1.4）不再报错
- `schema/taxonomy.json` 的 `version` 同步为 2.9.0（避免 `skew: taxonomy-vs-lock`）；
  仓库自有配置（`include` / `frontmatter_exempt` / `generated_files`）**未改**
- 补记：本仓 2026-11-18 已接入机器层（repo-kit 2.8.0 / spec 2.1.3），当时**未在 CHANGELOG 记录**，此处一并补上
- 验收：`REPO CHECK: PASS`、`KIT LOCK: PASS (v2.9.0, spec=2.1.4)`

## v1.14.0 · 2026-11-19

**收编两个独立文档仓，统一到本仓库。**

- `seedvr2-local-deploy`：5 条 12GB 实测坑 + 性能基准并入 `DEVELOPMENT.md`；2 份 UI 格式工作流原样收进 `workflows/SeedVR2-画布原件/`。
- `minimax-h3-local-deploy`：使用指南 / 16G 实测 / 8 条专属坑 / 4 份参考文档搬进 `docs/`，统一加 `MiniMax-H3-` 前缀；文档内相对链接已改。
- 两个子仓的 `AGENTS.md` 原样存为 `docs/*-AGENTS-历史快照.md`；归档后所有资料以本仓库为准。
- `launcher/README.md` 的 H3 链接改指向本仓文档；`design-tools` 索引同步标注两仓已归档。
- 两个子仓归档只读，内容以本仓库为准。

---

## v1.13.2 · 2026-10-30

**修「恢复」撞名毁画布原件的隐患（问题 3/4）+ 日志默认落盘。**

- `restore_workflows` 铺出的 API 图加 `[API] ` 前缀：ComfyUI 工作流目录里的同名文件是
  画布原件（UI 格式），仓库里是 API 图，原实现清空目录后恢复会顶替画布原件。
  本机已执行：11 个 `[API] ` 图铺入，画布原件 md5 未动；清单仍 15/16。
- `log_to_file` 默认开，启动时清理 7 天前的旧 `运行-*.log`。
- `verify_deploy.py` 瘦身（逻辑断言迁 `tests/test_deploy.py`）；文档去重
  （根 CHANGELOG 三条压缩成指针，AGENTS 基线只留最近三条，旧条目入 `docs/版本历史.md`）。

---

## v1.13.1 · 2026-10-30

**工程侧收口（启动器 v1.6.1）。** 发版脚本打包前强制跑两套用例（55 + 17，无 tkinter，失败即中止）；
`launcher/tests/manual/` 收编两个必须真开窗口的冒烟脚本；`tools/check_text.py` 查 `.ps1` BOM/行尾；
`运行时.config_drift_lines` 提示 `common.ps1` 与启动器 CONFIG 的路径不一致。
**CI 未启用**：改 workflow 文件要求 PAT 带 `workflow` scope，手上 token 只有 `repo`。

---

---

## v1.13.0 · 2026-10-30

**启动器 v1.5.0：模块拆分（主文件 1227 → 856、运行时 1188 → 753，新增 `部署卡.py` / `部署下载.py`）；
体积口径统一 10⁹；下载代理按源分治（ModelScope 直连）。** 发了 Release v1.13.0。
详情见 `launcher/CHANGELOG.md` v1.5.0。

---

---

## v1.12.0 · 2026-10-30

**启动器 v1.4.0：交接清单 P1/P2 六项落地（磁盘预检 / ffmpeg 一键装 / torch 自检 / 代理探测 /
项内进度 / GitHub 镜像回退）。** 详情见 `launcher/CHANGELOG.md` v1.4.0。

---

---

## v1.11.0 · 2026-10-27

**新增方案四 `04-VisualEnhancer/`（Merserk Visual Enhancer 部署启动器）；VEHelper v1.5.0 完成模块化重构与功能精简。本版一并纳入未单独发版的 v1.10.1。**

### 新增
- 新增 `04-VisualEnhancer/`：VEHelper 图形界面负责查最新版、16 段并行下载与续传、解压安装、启动官方 GUI。官方程序本体不入库，由界面按 GitHub 最新 Release 拉取。详见 `04-VisualEnhancer/README.md`。
- 版本查询走 `releases.atom` + `expanded_assets`，避开未认证 REST API 的 60 次/小时限制；资产下载带镜像回退。
- 新增 `VEHelper.spec`：单文件、无控制台、`collect_all("sv_ttk")`、UPX 关闭。

### 变更（VEHelper v1.5.0）
- 重构：原 693 行单文件拆为 `app / ui / downloader / release / installer / config / errors` 七个模块，`VEHelper.py` 只保留入口。
- 精简：移除 GPU 探测、磁盘空间探测、代理端口展示、「打开目录」按钮与长模型提示；代理探测改为下载内部兜底，界面不再显示。

### 发版产物
- `VEHelper-v1.5.0.exe` —— 单文件视觉增强启动器
- `ComfyUI-Launcher-v1.4.0.exe` —— ComfyUI 启动器（含此前未发版的 v1.10.1 内容）
- `video-upscale-deploy-v1.11.0.zip` —— 整包部署

---

## v1.10.1 · 2026-10-27

**启动器 v1.4.0：交接清单剩余 P1/P2 落地（磁盘预检 / ffmpeg 一键装 / torch 自检 / 代理探测 / 项内进度），部署脚本补 GitHub 镜像回退。**

### 变更
- 启动器新增：磁盘空间预检、ffmpeg 内置安装器（BtbN gpl 包 + rawvideo/libx265 能力探测）、torch/CUDA 后台自检、代理自动探测（7890/7891/10809/1080）、部署清单项内下载进度、GitHub 资产镜像回退（直连 → ghproxy.net → gh-proxy.com）。详见 `launcher/CHANGELOG.md` v1.4.0。
- `common.ps1` 新增 `Invoke-GhAsset`（curl 续传 + 镜像回退）；`01-Video2X/安装Video2X.ps1` 的发行包下载改走它，直连卡死时自动换镜像。
- 未完成项收敛到 `docs/交接-缺失下载部署.md` §9（含模块拆分、20 GB 整链实测、Video2X 端到端验收）。

### 发版产物
- `ComfyUI-Launcher-v1.4.0.exe` —— 单文件启动器（二进制名为 `ComfyUI启动器.exe`）
- `video-upscale-deploy-v1.10.1.zip` —— 整包部署

---

## v1.10.0 · 2026-10-27

**启动器改名「ComfyUI 启动器」（启动器 v1.3.0），并为 v1.2.23~v1.2.29 的改动首次补发 Release。**

### 变更
- 启动器对外名称：窗口标题 / 左栏品牌 / 启动日志统一为 **ComfyUI 启动器**，exe 产物改为 `ComfyUI启动器.exe`；源码文件名 `视频方案启动器.py`、桥接扩展 `video-launcher-bridge`、工作流子目录 `video-launcher` 保持不变（已安装在 ComfyUI 里，改名会断链）。详见 `launcher/CHANGELOG.md` v1.3.0。
- 本版同时纳入此前只进仓库、未发版的启动器改动：部署清单卡（15 → 16 项，新增「工作流目录」一键恢复）/ 按工作流分组卡片 / 实际占用大小列 / ModelScope 优先 + 8 段并行 + sha256 下载。

### 发版产物
- `ComfyUI-Launcher-v1.3.0.exe` —— 单文件启动器，放部署包任意层级双击即用（deploy_root 自动定位）；二进制本身即 `ComfyUI启动器.exe`，Release 资产名用 ASCII 以免下载链被中转服务改写
- `video-upscale-deploy-v1.10.0.zip` —— 整包部署（三套方案脚本 + workflows + 文档 + 启动器 exe）

---

## v1.9.2 · 2026-10-26

**修：启动器 v1.2.21 / v1.2.22 —— 图生视频首帧生效 + 界面裁切修复；本版起 Releases 提供整包下载。**

### 变更
- **启动器 v1.2.21**：修「图生视频首帧不生效」—— 根因是 I2V 工作流的提示词与 T2V
  逐字节相同、不符合 MiniMax 官方 I2VA 结构。现按官方 `base-en.txt` §2.1 逐字补
  首行对齐句 + 三字段（`提示词.py`）；H3 卡新增提示词输入框；输入放开图片；
  `mm_i2v` 改指专用画布原件。详见 `launcher/CHANGELOG.md` v1.2.21。
- **启动器 v1.2.22**：右栏详情卡第三个按钮「加载到画布」被切掉（详情盒写死 336px，
  SeedVR2 极致档实测需 367px）→ 改为按内容长高、只增不减；左栏长路径不再从单词
  中间断开（`wrap_at_separators`）；描述换行宽度修正。
- 两份 MiniMax API 图的 `width/height` 接回 `115 ResolutionSelector`（此前是孤儿节点）。
- ComfyUI 画布原件（本机 `user\default\workflows\` 下 12 张）全部中文化 + 参数标注
  —— 画布属本机运行数据不入库；本仓库 `workflows/` 下的 API 图不变。

### 发版产物（本版起新增）
- `VideoLauncher-v1.2.22.exe` —— 单文件启动器，放部署包任意层级双击即用（deploy_root 自动定位）
- `video-upscale-deploy-v1.9.2.zip` —— 整包部署（三套方案脚本 + workflows + 文档 + 启动器 exe）

---

## v1.9.1 · 2026-10-14

**修：ComfyUI 输出根统一到 `$OUTPUT_DIR`，FlashVSR 批量脚本不再写死 `$COMFY_DIR\output`。**

背景：ComfyUI 的输出根由启动参数 `--output-directory` 决定，而工作流里的输出节点用的是
**相对** `filename_prefix`，所以输出根一变、产物落点跟着变。

### 变更
- `02-FlashVSR/批量放大.ps1`：`$comfyOutDir` 由 `Join-Path $COMFY_DIR 'output\upscaled'`
  改为 `Join-Path $OUTPUT_DIR 'upscaled'`。旧写法在"输出根被指到别处"的机器上，
  会让下面按差集取产物**一个都找不到**，表现为「跑完了但没找到输出文件」。
- 同文件 `-AutoStart` 分支拉起 ComfyUI 时补 `--output-directory $OUTPUT_DIR`，
  否则它起的服务与「启动器 / 启动ComfyUI.ps1 起的」不是同一个落点。
- 配套的启动器侧改动见 `launcher/CHANGELOG.md` 的 v1.2.20。

### 现在三处一致

| 谁启动 ComfyUI | 输出根 |
|---|---|
| `00-ComfyUI底座/启动ComfyUI.ps1` | `$OUTPUT_DIR`（原本就传） |
| 启动器 `launcher/` | `CONFIG["output_dir"]` ← v1.2.20 补上 |
| `02-FlashVSR/批量放大.ps1 -AutoStart` | `$OUTPUT_DIR` ← v1.9.1 补上 |

`01-Video2X`（Vulkan）与 `03-SeedVR2`（自带 CLI）不经过 ComfyUI，不受影响。

---

## v1.9.0 · 2026-10-14

**两个仓库合并：`video-launcher` 整体并入本仓库的 `launcher/`，旧仓库归档只读。**

至此「装环境」和「日常使用」在同一棵树里。v1.8.0 那次工作流改名要同步三处
（本仓库文件名 → 启动器源码里的路径字符串 → ComfyUI 画布原件），合并后至少砍掉一处。

### 新增
- [`launcher/`](launcher/)：原 `video-launcher` 仓库全部 12 个受控文件，**连同完整提交历史**并入
  ——用的是 `git subtree`，不是搬文件压平，历史提交在新仓库里仍可 `git log` 追溯。
- 根 [README.md](README.md) 重写门面：讲清「部署包 + 图形启动器」两件事；安装顺序末尾接上启动器；
  「图形界面」一节给出 A（启动器）/ B（纯脚本）两条路径；目录结构与文档索引补上 `launcher/`。

### 变更（launcher 侧，版本同步升到 v1.2.19）
- **`deploy_root` 支持自动定位**：程序在 `<部署根>/launcher/` 下时自动认上一级，
  新用户 clone 完**零配置**即可用。优先级：显式配置 > 自动定位 > 内置兜底值。
- `APP_VER` → v1.2.19。

### 注意
- `Simiely/video-launcher` 旧仓库归档只读，历史上限至 v1.2.18，不再接受新提交。
- exe 仍**不入库**：本仓库受控文件总共才 ~700 KB，而 exe 单个 13 MB，进来会膨胀 20 倍。继续走 Releases。

---

## v1.8.0 · 2026-10-14

工作流统一改名 + 目录收敛，并把转换器残次品清出去。**不改任何一套方案的跑法**，
只动文件名与索引；改名前整目录已备份。

### 命名规则：`<引擎>-<效果>-<档位>.json`

原来是三套命名混用（`FlashVSR-12G-*`、`seedvr2_upscale_*`、`FlashVSR放大工作流-*`），
看文件名读不出「哪个模型、什么效果」。现在统一成
**引擎 + 效果（放大倍率 / 目标分辨率 / 生成方式）+ 档位**：

- FlashVSR 是**倍率型**（输出 = 输入 × scale）：`FlashVSR-放大2x-有声素材.json`
- SeedVR2 是**目标分辨率型**（指定短边像素）：`SeedVR2-放大1080p-省显存.json`
- MiniMax H3 是**生成型**（不是放大）：`MiniMax-H3-文生视频T2V.json`

### 目录收敛：撤销 `API导出/`，11 份并成 3 个分类目录

`workflows/API导出/` 是画布原件的 API 格式镜像，**全仓零代码引用**（启动器只引用
`workflows/FlashVSR|SeedVR2|MiniMax`），且与已推送的图重复。本版把它拆散归位：

| 原位置 | 新位置 |
|---|---|
| `API导出/WB长视频放大.json` | `FlashVSR/FlashVSR-长视频2x-自动分段.json` |
| `API导出/seedvr2_12G_平衡版.json` | `SeedVR2/SeedVR2-放大1080p-省显存.json` |
| `API导出/seedvr2_fast_res1024_batch9.json` | `SeedVR2/SeedVR2-放大1080p-快速预览.json` |
| `API导出/seedvr2_修复版_1080p.json` | `SeedVR2/SeedVR2-放大1080p-画质修复.json` |
| `API导出/SeedVR2-HD视频放大-示例.json` | `SeedVR2/SeedVR2-放大HD-官方示例.json` |

### 清出 5 份残次品 / 重叠档（移到本地 `workflows/_弃用-工作流/`，已 gitignore）

- **转换器残次品 3 份**（`FlashVSR放大工作流-12G-` 的 提速版 / 无音轨素材 / 画质优先）：
  `VHS_VideoCombine` 缺**必填**输入 `images`
  （依据 `ComfyUI-VideoHelperSuite/videohelpersuite/nodes.py:245` 的 `INPUT_TYPES()`）。
  画布原件本来有连线（`images link=7`、`frame_rate link=8`、`video_info link=5`），
  是 `ui_to_api` 把连线丢了、`frame_rate` 还被写成字面量 `8`（疑把 link id 当值）。
  直接 `POST /prompt` 会被 `validate_prompt` 拒：`Required input is missing: images`。
- **与 1080p 标准档重叠 2 份**（`seedvr2_upscale_1080p` / `_fixed`）：同一张图，
  只差 `batch_size`（33 vs 21）与 `swap_io_components`（false vs true）/ `offload_device`（none vs cpu）。

### 顺带

- `FlashVSR-长视频2x-自动分段.json` 里写死的输入路径由本机私有目录
  （`D:\261004\demo\...`）改为仓库约定路径 `E:\VideoUpscale\input\test_720p_2s.mp4`。
- 上游联动：ComfyUI 画布原件（`user/default/workflows/`）同步改成同名，
  启动器 `video-launcher` v1.2.18 的路径引用与 `WF_UI_SOURCES` 一并更新。

---

## v1.7.0 · 2026-09-30

把 SeedVR2「编码器路径」这个遗留问题一次定位到底，补齐 ffmpeg 的**固定落点**与**开跑前自检**，
并**首次把 3 处只在本机改过、从未推送的修复补上仓**。本版不改三套方案的功能行为。

### 定位：不是 ffmpeg 不完整，是子进程环境被重写

- **更正一处长期误判**：`common.ps1` 注释与手册曾断言 TRAE 自带的 ffmpeg 是
  `--disable-everything` 精简构建。实测 `%APPDATA%\TRAE SOLO CN\...\app\ffmpeg\ffmpeg.exe`
  是 **gyan.dev 8.1-full**，rawvideo / libx264 / libx265 齐全，同目录还有 `ffprobe.exe`。
- **真实机制**：`inference_cli.py` 写死裸命令 `ffmpeg`（`shutil.which` 校验 +
  `subprocess.Popen(['ffmpeg', ...])` 编码），全表没有 `--ffmpeg_path` 参数 ⇒ 只认 PATH；
  而某些宿主（AI agent 的执行环境）**创建子进程时用固定快照重写环境**，
  运行时改 `$env:PATH` 传不到子进程。
- 复现证据（同一进程内三件事同时成立）：`Enable-FfmpegOnPath` 返回正确路径 →
  父进程 `$env:PATH` 含该目录 → 子进程 `shutil.which('ffmpeg')` 仍为 `None`，
  而 `os.path.isfile(<该路径>)` 为 `True`、`PATHEXT` 正常。
  旁证：子进程 PATH 里**有**注册表级用户 PATH 中的条目，却没有运行时注入的那条。
- **结论**：运行时注入在普通终端有效、在改写环境的宿主里无效 ⇒ 两机制互为兜底，
  但**只有写进注册表级用户 PATH 才在所有场景下成立**。

### 新增

- `03-SeedVR2\批量放大.ps1`：`Enable-FfmpegOnPath` 之后增加**真实子进程复核** ——
  用 venv python 跑一次 `shutil.which('ffmpeg')`，拿不到就以明确文案立刻报错，
  不再等到 CLI 抛出 `requires ffmpeg in PATH` 才失败。
- `README.md`：环境要求补 ffmpeg 一条（**完整构建** + 推荐落点 + 指向手册常见问题第 8 条）。

### 修复（补推本机既有改动，此前只在本地）

- `common.ps1`：`$ErrorActionPreference` 由 `'Stop'` 改为 `'Continue'` ——
  `Stop` 会把 python/git 写到 stderr 的**普通日志**当致命错误，导致 ComfyUI 节点自检、
  SeedVR2 自检**误判失败**（脚本里真正的失败都用显式 `throw` / `$LASTEXITCODE` 判定）。
- `00-ComfyUI底座\安装ComfyUI.ps1`：新增 `PIP_TORCH_INDEX_CU130` 覆盖开关，
  未设置时行为与原来完全一致（仍走 `download.pytorch.org`）。
- `02-FlashVSR\安装FlashVSR.ps1`：节点自检的失败判据去掉裸 `Traceback`
  （ComfyUI 退出阶段 filelock 等组件会打印无害 Traceback，必然误报），
  改用精确标志 `Cannot import` / `Failed to import` / `ImportFailed` / `IMPORT FAILED`。

### 文档

- `docs\使用指南.md`：常见问题第 8 条重写 —— 先区分「ffmpeg 是精简构建」与
  「子进程环境被重写」两类成因，再给出注册表级 PATH 的确定解法与自检方式；
  修订记录新增第 29 条。
- `AGENTS.md`：更正 ffmpeg 那条关键坑，新增「别再把 TRAE 自带 ffmpeg 当精简构建」，
  基线更新至 v1.7.0。

### 推荐落点（本机已按此落地）

```
<UPSCALE_ROOT>\ffmpeg\bin\
  ffmpeg.exe    <- 完整构建（含 rawvideo 与 libx264/libx265）
  ffprobe.exe
```
把该目录写进**用户级** PATH，并设用户级 `FFMPEG_PATH`；`<UPSCALE_ROOT>` 默认值见 `common.ps1`。

---

## v1.6.0 · 2026-09-28

图形界面通路补齐：新增 `workflows/` 目录（拖入即用的工作流配置），启动脚本支持指定输出目录，
并把本轮**只有图形界面实跑才会暴露**的问题与实测数据固化下来。

### 新增

- **`workflows/` 目录**：按方案分类的图形界面工作流，拖进 ComfyUI 网页即自动还原节点图
  - `workflows/README.md` —— 索引、用法、参数速查、实测性能
  - `workflows/FlashVSR/FlashVSR-12G-有声素材.json`
  - `workflows/FlashVSR/FlashVSR-12G-无音轨素材.json`
  - `workflows/SeedVR2/SeedVR2-12G-1080p.json`
- **`启动ComfyUI.ps1` 新增 `-OutputDirectory`**：默认取 `common.ps1` 的 `UPSCALE_IO\output`，
  图形界面产物与命令行脚本落点一致（原来默认落在 `C:\AI\ComfyUI\output`）。
- `AGENTS.md` 新增三条关键坑（无音轨素材、输出路径硬校验、scale 超线性）。

### 关键问题与方案

- **图形界面跑无音轨素材必崩**。`VHS_LoadVideoPath` 的 `audio` 输出是惰性对象，被下游引用时才
  调 `get_audio()`；源无音频流时 ffmpeg 报 `Output file does not contain any stream`，
  VHS 把 stderr 包成 Exception 抛出，**不做降级**，任务在第一个节点就 error。
  → 方案：工作流拆成「有声素材版 / 无音轨素材版」两个文件，后者不连 `audio` 线。
- **产物不能写到 output 根目录之外**。实测 `folder_paths.get_save_image_path()`：
  相对子目录 OK；绝对路径（跨盘/同盘）、`..\..` 全部抛
  `Saving image outside the output folder is not allowed.`
  → 想换落点只能改 `--output-directory`，改不了单个工作流的输出位置。
- **ComfyUI 的软中断打不断 CUDA 算子**。`POST /interrupt` 返回 200、日志也打印
  `Global interrupt`，但队列仍 `running`、GPU 仍 100%（VAE 的 tiled CUDA kernel 要等算子返回）。
  → 只能终止进程：`netstat` 找 8188 的 PID → `Stop-Process -Force`。
  停止后按三项核验：端口释放 / 显存回落 / `nvidia-smi --query-compute-apps` 无 python。

### 实测数据（RTX 4070 SUPER 12G）

**FlashVSR 两档对比**（同为 `tiny-long`，源 1280×720 / 24fps）：

| 配置 | 输出 | 时长 | 每帧耗时 |
|---|---|---|---|
| `scale 2` | 2560×1440 | 48 帧 | **3.5 s/帧** |
| `scale 3` | 3840×2160 | 143 帧 | **≈17 s/帧**（端到端 41 分 46 秒）|

→ **scale 的提升是超线性的**：2→3 面积只涨 2.25 倍，耗时涨约 5 倍（tile 数与单 tile 窗口同时变大）。
按倍率估时间会严重低估，要按**输出分辨率**估。

**`crf` 对文件大小的影响**（`h264-mp4`，4K 素材二次编码对照）：

| crf | 相对 19 |
|---|---|
| 17 | +31.9% |
| 19 | 基准（VHS 默认）|
| 23 | −45.6% |

规律：**每 +2 约小 21%，每 +6 约减半**（与 x264 的 `2^(-2/6)=0.794` 吻合）。
**建议填 17**：该任务中编码只占 43 秒 / 总 2506 秒 = **1.7%**，
多花几秒换回 40 分钟推理的细节，非常划算。

**闪退排查结论（无音轨素材）**：14:18 首次实跑 `Group 2133702107_1.mp4` 在 node 1 报
`VHS failed to extract audio` → 比对素材库发现**该批 20+ 个素材无音轨**；
断开音频连线后同素材以 `frame_load_cap=1` 快速验证 **85.1 秒 success**（2560×1440）。

### 文档

- `workflows/README.md`：新增（含「为什么用 API 格式 JSON 而不是 UI 格式」的源码依据）
- `README.md`：目录结构、文档索引、快速开始三处补入 workflows 与图形界面入口
- `AGENTS.md`：基线更新到 v1.6.0，补三条坑

---

## v1.5.0 · 2026-09-24

方案三 SeedVR2 本机部署跑通（RTX 4070 SUPER 12G）。这一版修的问题全部是**只有真跑一遍才会暴露**的——
前两轮是读源码核对，这次是端到端实跑，暴露了 5 处错误，其中 2 处是硬 bug。

### 修复

- **硬 bug：`Test-FfmpegX265` 函数不存在**。`03-SeedVR2/批量放大.ps1` 调用了它，但 `common.ps1`
  里从未定义，一加 `-TenBit` 就报「无法将"Test-FfmpegX265"项识别为 cmdlet」。已改为
  `Resolve-FfmpegTool -NeedX265`。
- **硬 bug：探测出完整版 ffmpeg 路径并不能让 CLI 用上它**。`inference_cli.py` 里写死了裸命令
  （校验用 `shutil.which("ffmpeg")`、编码用 `subprocess.Popen(['ffmpeg', ...])`），只认 PATH。
  新增 `Enable-FfmpegOnPath`，把完整版目录插到当前进程 PATH 最前面，子进程才会拿到对的那个。
  本机 PATH 第一个是 TRAE 自带的 `--disable-everything` 精简版（无 rawvideo、无 libx265），
  不改 PATH 必崩（`Unknown input format: 'rawvideo'`）。
- **音轨丢失**：SeedVR2 的 CLI 完全不处理音频（`add_argument` 全表里没有任何音频项），
  输出天然无音轨。新增 `Restore-AudioTrack`（ffmpeg `-c:v copy -c:a copy` 流拷贝），
  单文件模式与目录模式都会在收尾时回接源音轨。
- `安装SeedVR2.ps1` / `检查环境.ps1`：ffmpeg 判断从 `Test-Cmd 'ffmpeg'`（会被精简版误判为可用）
  改为 `Resolve-FfmpegTool` 按能力探测，并区分「完整版 / 无 libx265 / 没有」三档提示。
- **目录模式产物命名不一致 + 重复计算**：SeedVR2 目录模式沿用输入文件名（无后缀），与方案一（`_2x`）、
  方案二（`_4x_flashvsr`）不一致；若「输入目录 == 输出目录」还会直接覆盖源文件。
  已统一改为 `<原名>_<分辨率>p_seedvr2.mp4`，并加 `-Overwrite` 保护。
  另外把「输出是否已存在」的检查**提前到开跑前**——原来放在 CLI 跑完之后，等于每次都白算一遍
  （实测：已有产物时从 3 分 36 秒降到 1.7 秒秒退）。
- **README 与两处安装脚本的提示行残留 `-Input`**：v1.4.0 只改了脚本参数名，漏改这些文案，
  照抄会报「找不到参数 `-Input`」。全部改为 `-InputPath`。
- 文档常见问题第 4 条原写「SeedVR2 的 CLI 会自动保留音轨」——**完全错误**，已更正。
- **图形界面小节写「搜 `SeedVR2` 能看到全部 4 个节点」**：实测是 **9 个**。该节点走 ComfyUI 新版
  `comfy_entrypoint` 扩展接口注册，`__init__.py` 里没有 `NODE_CLASS_MAPPINGS`，所以光看源码
  grep 不到——只有起一次服务查 `/object_info` 才能确认。
- **未提示下拉框选型陷阱**：`SeedVR2 (Down)Load DiT Model` 的下拉框会列出注册表里全部 10 个
  DiT 模型（含 7B 与 GGUF），与文件是否在本地无关。12G 卡误选 7B 会先自动拉十几 GB 再 OOM，
  已在手册该小节加粗提示「保持默认」。

### 新增

- `common.ps1`：`Enable-FfmpegOnPath`（把可用 ffmpeg 注入子进程 PATH）
- `common.ps1`：`Get-FFmpegExe` / `Get-FfprobeExe` / `Test-HasAudio` / `Restore-AudioTrack`
- 使用指南新增「RTX 4070 SUPER 12G 实测」小节：分阶段耗时表 + 换算 + 提速建议
- 使用指南常见问题新增第 8 条（ffmpeg 精简构建的识别与处置）、第 9 条（用 ffprobe 自检输出）

### 实测数据（4070 SUPER 12G，`-Profile 12g` = 3B FP8 + BlockSwap 24 + VAE 分块）

源：1280×720 / 48 帧 / 2.0 秒 / h264 + AAC

| 阶段 | 耗时 | 说明 |
|---|---|---|
| VAE 编码（10 批 × 5 帧） | 约 31 s | 3.1 s/批 |
| DiT 扩散（10 批） | 约 40 s | 3.9 s/批，BlockSwap 24/32 |
| VAE 解码（10 批） | 约 130 s | 13 s/批，**全链路最慢** |
| 后处理 + 封装 | 约 8 s | LAB 色彩迁移 |
| **合计** | **209 s** | **约 4.4 s/帧**；脚本端到端 3 分 36 秒 |

- 启动显存余量 10.81 GB / 11.99 GB，全程无 OOM
- 输出校验（单文件模式与目录模式**两条分支**均验证）：
  `h264 High` / 1920×1080 / 48 帧（与源一致）/ AAC 94 帧（与源一致）/ 4.75 MB
- 换算：24fps 素材约 **17.6 小时/10 分钟片**，印证对比表"数小时级"的定位
- 图形界面通路单独验证：ComfyUI 0.37.0 冷启动 `seedvr2_videoupscaler` 导入 1.9 秒无报错，
  9 个节点全部注册；DiT 下拉默认值 = 已下载的 3B FP8（选项共 10 个，见上「未提示下拉框选型陷阱」）
- 复核：目录模式完整重跑一次（218 s 推理 / 0.22 fps，脚本 3 分 46 秒），产物与首次一致

### 技术说明

- **解码比扩散慢三倍多**，与"扩散模型慢在扩散"的直觉相反：VAE 分块 + 逐批 CPU 往返是主因。
  12G 上这是必要代价——关掉 `-TiledVae` 实测直接 OOM。
- 修复前那次"跑通"的输出其实是 `codec_name=mpeg4`（MPEG-4 Part 2），说明走的是 opencv 回退
  路径，ffmpeg 后端从未真正生效。**这也是为什么必须用 ffprobe 校验编码，而不是只看"跑完了"**。
- 清理了 1010 MB 下载残留：早期 `huggingface_hub` 失败留下的 `.cache\huggingface\download\*.incomplete`
  在改用 curl 后已无用途。

---

## v1.4.0 · 2026-09-24

方案二 FlashVSR 本机部署跑通（RTX 4070 SUPER 12G），并修复脚本与文档中的参数名不一致问题。

### 新增

- `02-FlashVSR/workflow_api.json`：可直接 POST 给 ComfyUI `/prompt` 的 API 格式工作流
  （`VHS_LoadVideoPath` → `FlashVSRNode` → `VHS_VideoCombine`，含音轨回接）
- 使用指南新增「RTX 4070 SUPER 12G 实测」小节：速度、显存峰值、分块必要性

### 修复

- **参数名冲突**：`02-FlashVSR/批量放大.ps1` 与 `03-SeedVR2/批量放大.ps1` 的 `-Input`
  与 PowerShell 自动变量 `$input` 冲突，导致 `Get-VideoFiles -Path $Input` 拿到空字符串而报
  `Cannot bind argument to parameter 'Path' because it is an empty string`。
  统一改名为 `-InputPath`（方案一早在 v1.1.0 已改，这两个脚本漏改）。
- **HF 下载函数**：`common.ps1` 的 `Invoke-HfDownload` 用 `python -c` 传多行代码时引号被 shell 吃掉，
  生成 `inc == *`、`inc.split(,)` 这类非法语法。改为写临时 `.py` 文件再执行。
- 使用指南中 9 处 `-Input` 示例同步改为 `-InputPath`。

### 实测数据（4070 SUPER 12G，tiny 模式，tiled_vae/tiled_dit 默认开启）

| 源 | 帧数 | 输出 | 耗时 | 速度 |
|---|---|---|---|---|
| 1280×720（约 6 秒） | 143 | 2560×1440 | 586 s | 4.10 s/帧 |
| 1280×720（2 秒） | 48 | 2560×1440 | 196 s | 4.08 s/帧 |

- 显存峰值约 11.4 GB / 12.3 GB，GPU 利用率 100%
- 帧数、帧率、音轨原样保留
- **关掉 `tiled_dit` 或 `tiled_vae` 必然 OOM**（节点申请 19.02 GiB > 12G 上限 11.99 GiB），
  12G 卡必须保持分块开启；分块会把 720p 输入切成 18 个 256px 空间块逐个推理

### 技术说明

- FlashVSR 权重仓库为 `JunhaoZhuang/FlashVSR-v1.1`，共 8 个文件约 6.5 GB，
  落到 `ComfyUI\models\FlashVSR-v1.1`（节点源码 `nodes.py` 里 `model_path = models_dir / model` 写死这个布局）
- 主模型 `diffusion_pytorch_model_streaming_dmd.safetensors` 约 5.29 GB / 825 个张量，
  校验方式：读 safetensors 头部的 JSON 长度并解析张量表
- hf-mirror 的 xet 传输协议在拉大文件时不稳定，需设 `HF_HUB_DISABLE_XET=1` 并降为单线程续传

---

## v1.3.0 · 2026-09-24

GUI 稳定性修复 + 深色主题。

### 修复

- **核心修复**：GUI 改用 `System.Diagnostics.Process` + cmd 重定向启动 video2x，替代 `Start-Job`（PowerShell 后台任务在 WinForms 事件中状态检测失效）
- **参数拼接**：修复 `crf=` 与数字间被拆成两个参数的 bug（`'crf=' + $Crf` 改成 `"crf=$($Crf)"` 字符串插值）
- **跳过校验**：输出文件小于 10KB 视为损坏，自动删除重新处理，避免 48 字节空文件被误判为已完成
- **完成检测**：Timer 轮询进程 `HasExited`，处理完后正确显示结果并弹框
- **作用域修复**：所有在事件/函数中访问的变量改用 `$script:` 作用域

### 新增

- **深色主题**：VS Code 风格深色界面（背景 `#1e1e1e`，输入框 `#2d2d30`，文字 `#d4d4d4`）
- **实时日志**：video2x 的完整输出实时显示在日志面板，方便排错
- **命令回显**：日志里显示实际执行的 video2x 命令行
- **窗口加高**：680px 高度，底部状态区域不再被裁切

### 技术说明

- 用临时日志文件 + Timer 轮询的方式实现输出回显，避免跨线程操作 UI 控件
- 所有类型构造统一使用 `[Type]::new()` 语法，避开 PowerShell 5.1 `New-Object` 参数解析 bug

---

## v1.2.0 · 2026-09-24

新增 Video2X 图形界面（WinForms），不用记命令行参数，窗口里点几下就能放大。

### 新增

- `01-Video2X/Video2X_GUI.ps1`：原生 Windows 窗口界面
  - 选文件或文件夹作为输入
  - 四种处理器：Real-CUGAN / Real-ESRGAN / Anime4K / RIFE
  - 模型下拉自动联动（换处理器自动刷新模型列表，换模型自动调整可用倍数）
  - CRF 画质滑块（15-28，实时提示"高质量/平衡/体积小"）
  - 显卡选择（自动枚举 Vulkan 设备）
  - 进度条 + 深色日志面板
  - 处理完弹窗提示，可一键打开输出目录
  - 自动跳过已完成、关闭时确认

### 技术说明

- 用 PowerShell WinForms 实现，无需额外安装
- 后台 Job 处理视频，界面不卡死
- 所有构造函数使用 `[Type]::new()` 语法（避开 PowerShell 5.1 `New-Object` 参数解析 bug）

---

## v1.1.0 · 2026-09-24

方案一 Video2X 本机部署验证通过（RTX 4070 SUPER），修复部署中发现的问题，并补充实测性能数据。

### 修复

- `01-Video2X/安装Video2X.ps1`：GitHub API 调用加 token 认证，避免匿名限流导致安装失败
- `01-Video2X/批量放大.ps1`：参数名 `-Input` 改为 `-InputPath`（`$Input` 是 PowerShell 自动变量，会导致绑定失败）
- `01-Video2X/批量放大.ps1`：成功判断从「退出码 0」改为「输出文件存在且 > 0」——Video2X 6.4.0 Windows 版 Vulkan 清理阶段偶发非 0 退出，但文件实际正常

### 新增

- `docs/使用指南.md`：补充 RTX 4070 SUPER 实测性能表（Real-CUGAN / Real-ESRGAN / Anime4K / RIFE 四项速度与耗时估算）

### 验证结果（RTX 4070 SUPER 12G）

- Video2X 6.4.0 安装正常，Vulkan 正确识别 RTX 4070 SUPER
- Real-CUGAN 2x：~33 FPS（360p → 720p）
- Real-ESRGAN 4x：~27 FPS（360p → 1440p）
- Anime4K 2x：~100 FPS（360p → 720p）
- RIFE 2x 补帧：~298 FPS（30fps → 60fps）
- 批量脚本：跳过已完成、参数前置校验、目录批量处理全部正常

---

## v1.0.0 · 2026-09-24

首个可用版本。三套方案（Video2X / FlashVSR / SeedVR2）的安装与批量放大脚本全部落地，并逐条对照官方源码核对完毕。

### 新增

- `检查环境.ps1`：显卡 / 驱动 / git / Python / ffmpeg / 磁盘体检，并给出这台机器该走哪条路（只读，不改任何东西）
- `common.ps1`：路径配置、ComfyUI 节点安装、HF 镜像下载、模型文件校验、ComfyUI HTTP API 封装
- `00-ComfyUI底座/`：ComfyUI + CUDA 版 PyTorch + ComfyUI-Manager 的安装与启动
- `01-Video2X/`：便携版安装 + 批量放大（Real-CUGAN / Real-ESRGAN / Anime4K / RIFE）
- `02-FlashVSR/`：节点与权重安装 + 走 ComfyUI HTTP API 的批量放大
- `03-SeedVR2/`：节点与按档位权重安装 + 走节点自带 CLI 的批量放大
- `docs/使用指南.md`：完整部署手册（执行顺序、每步作用、参数说明、图形界面连线表、常见问题）

### 修正

相对初稿改正 23 处错误，逐条依据见 [docs/使用指南.md](docs/使用指南.md) 的「本次修订记录」。要点：

- SeedVR2 档位命名两套对不上 → 统一为 `12g / 16g / 24g`
- SeedVR2 7B FP8 权重名与所属仓库写错 → 按节点 `MODEL_REGISTRY` 更正为 `_mixed_block35_fp16`（`AInVFX` 仓库）
- SeedVR2 批量脚本传了不存在的 `--allow_vram_overflow` → 移除（上游 README 超前于代码）
- SeedVR2 批量脚本新增显式 `--model_dir`，产物识别改为按时间戳
- FlashVSR：给 NVENC 传 `crf` 改为 `bitrate` + `megabit`；冒烟测试改用 `--quick-test-for-ci`；补 `posi_prompt.pth` 校验
- Video2X：删除不存在的 `realesr-generalv3`；`--list-gpus` 改为 `--list-devices`；补三张模型白名单与缩放倍数校验
- 文档：体积口径统一为 1 GB = 10⁹ 字节；FlashVSR 速度按官方论文口径更正；节点显示名按源码校正
- `检查环境.ps1`：16G 档位建议与手册对齐；Video2X 体积由「3 GB」更正为约 0.2 GB；多卡提速表述与手册统一

### 已核对确认的关键事实

以下结论逐字比对过官方源码，**不要凭印象改回去**（完整清单见手册「本轮已复核确认无误的关键点」）：

- Video2X 全部命令行开关、模型白名单、Anime4K 着色器名 —— 对齐 6.4.0 的 `argparse.cpp` / `validators.cpp`
- FlashVSR 节点 `class_type`、输入名、取值域 —— 对齐节点 `nodes.py`
- VideoHelperSuite 的 `Load Video (Path)` 输出顺序与各视频格式的编码字段 —— 对齐节点源码与 `video_formats/*.json`
- SeedVR2 CLI 的 24 个参数、取值范围、互斥依赖 —— 对齐 `inference_cli.py` 的 `add_argument` 全表
- SeedVR2 七个权重文件名与各自所属仓库 —— 对齐 `src/utils/model_registry.py`