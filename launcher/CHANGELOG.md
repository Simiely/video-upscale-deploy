# Changelog

本文件记录本项目的版本变更。格式：版本号 + 日期 + 变更分类。

## v1.17.0 · 2026-12-29

**新增云端预设同步：启动器自动检查 GitHub main 的工作流预设并只拉取变更项，失败回退本地内置。**

### 新增
- `预设同步.py`：拉取 `workflows/preset-index.json` 清单，按文件名前缀/模型目录映射到当前显存档位；只下载新增或变更的 UI JSON，校验 sha256 与 `nodes` UI 格式后原子写入 `workflow-library`
- `workflows/preset-index.json` + `tools/update_workflow_index.py`：仓库内 UI 预设清单（27 份，含 LTX 2 档），记录每份路径、大小与 sha256；CI/单测守卫索引不得过期
- 工作流卡新增「同步预设」按钮：手动触发 GitHub 云端同步并写日志；启动器在显存档位探测完成后自动后台检查一次
- `部署资源.py` manifest 升级为 `version: 2`，记录每份预设来源 `local` / `remote`：远端已更新的文件不会被本地旧部署包反向降级；云端同步同样保留用户改过的文件、不复活用户删除项
- 网络失败/清单或哈希异常自动回退 `auto_sync_workflows` 本地内置补齐，不阻塞界面

### 验证
- 启动器单测全量通过（新增 `tests/test_preset_remote.py` 8 个与控制器云端同步 3 个）：清单校验、哈希错误重试、只下载新增/变更、用户文件保护、删除不复活、12G/16G 过滤、远端不被本地降级
- `tools/update_workflow_index.py --check` 与全量 `compileall` 通过

## v1.16.0 · 2026-12-27

**新增显存档位（12G / 16G）与 LTX-2.5 视频生成接入。**

### 新增
- `运行时/显存.py`：`normalize_profile` / `detect_vram_gb` / `resolve_profile` / `profile_matches_gpu` / `workflow_profile_dest` 等纯函数；`nvidia-smi` 探测失败回退 12g
- **架构收敛（P0）**：规则拆分到 `领域/档位.py`（纯函数，不依赖 IO / 运行时 / UI），探测拆分到 `运行时/显存探测.py`（纯解析 `parse_vram_mb_text` + 子进程 `detect_vram_gb`），`运行时/显存.py` 保留旧 import 面；启动时显存探测改为 `JobRunner` 后台执行，`_init_vram_state()` 不再同步等待 `nvidia-smi`，探测回调回主线程后再处理自动切档 / 跨机器弹窗，探测期间用户手动点档不被覆盖
- 顶栏「显存档 12G / 16G」直切：写回 `启动器配置.json` 的 `vram_profile` 与 `vram_profile_hw`，触发工作流按档位同步；配置来自另一台机器且与本机显存不符时启动弹一次选择（异步探测完成后提示）
- `部署清单.py`：`ltx25` 组 4 项（扩散模型 / 文本编码器 / 视频+音频 VAE / 潜变量上采样），`manual=True` 只做本地检查；部署清单 30 项 / 10 组 → 34 项 / 11 组
- `部署资源.py`：`MODEL_FOLDERS` 增加 `LTX-2.5`，`LTX*` 工作流归入该文件夹；带 `12G/` `16G/` 的内置工作流只同步当前档位并剥掉档位目录
- `workflows/LTX-2.5/{12G,16G}/`：T2V / I2V / FLF2V 共 6 份官方模板派生 UI 工作流
- `ui/dialogs.py`：新增通用 `ask_choice` 模态选择弹窗

### 验证
- 启动器单测 215 个（新增 `tests/test_vram_profile.py` 11 个 + 探测/领域契约 4 个 + 领域分层守卫 1 个）；pylint E 级 10.00/10；`check_text` / `check_ps` / `check_repo` 通过
- UI 冒烟 34 项清单与全部既有断言通过（含「构造返回时未同步等待 nvidia-smi」「后台探测回调回到主线程」）；端到端脚本验证 12G↔16G 切换会更新目标工作流且不产生两套文件
- CI `repo-check.yml` 新增 Windows 任务 `launcher-tests`：`compileall` + 启动器全量 unittest
- LTX-2.5 权重未下载（gated，需手动），未做 12G/16G 实机出片

## v1.15.0 · 2026-12-27

**新增 Wan 2.2 本地视频生成部署与工作流支持。**

### 新增
- `部署清单.py`：新增 `wan_common` / `wan5b` / `wan14b` 三组共 8 项权重（UMT5-XXL、5B DiT、Wan 2.2 / 2.1 VAE、A14B T2V/I2V GGUF × 4、4 步 LoRA × 4），部署清单 22 项 / 7 组 → 30 项 / 10 组
- `部署资源.py`：`MODEL_FOLDERS` 增加 `Wan2.2`，`Wan2.2-*` / `Wan22-*` 文件自动归入 `workflow-library/Wan2.2/`
- `06-Wan2.2/安装Wan2.2.ps1`：安装 ComfyUI-GGUF（锁定 commit）并做节点加载自检；配套 4 份 Wan 2.2 UI 工作流

### 验证
- 单测 199 个、`check_text` / `check_ps` 通过
- 5B T2V/I2V 与默认 1280×704 / 121 帧出片通过；A14B 权重尚未下完，工作流完成节点/连线校验

## v1.14.0 · 2026-12-25

**主页面新增「输出目录」直达条：路径 + 一键打开按钮。**

### 界面
- 主页面在「工作流 / 环境」卡与「运行日志」之间新增输出目录条：显示当前 `output_dir`，右侧「打开输出目录」按钮调用系统资源管理器直接打开
- 设置弹窗里的「打开输出目录」复用同一逻辑；设置里修改 `output_dir` 后主页面路径同步更新
- 目录不存在或打不开时弹窗提示并写入运行日志；窗口最小 820×620 下按钮与日志区不被裁切
- 日志区最小高度 220 → 180，为新增输出目录条留出空间（默认 900×700 下日志仍完整显示）

### 验证
- 单测 199 个、`pylint --enable=E` 10.00/10、`check_text` 通过；UI 冒烟新增输出目录按钮存在/路径一致/按钮宽度/可调用打开/不越底边 5 项检查全部通过
- 临时目录构建新 exe 并隔离启动验证窗口正常（v1.13.1 未含本功能）

## v1.13.1 · 2026-12-25

**修复在线更新替换后新版本启动即退并回滚的问题。**

### 修复
- `在线更新.apply()` 拉起替换脚本前剥离 PyInstaller 单文件内部环境变量（`_PYI*`、`_MEIPASS*`）。旧启动器是 frozen 子进程，原样继承这些变量时，替换脚本 `Start-Process` 的新 exe 会误判为旧包解包子进程并立即以 `ExitCode=-1` 退出，触发回滚
- 新增单测 `test_apply_strips_pyinstaller_env_for_new_exe` 守卫该行为

### 验证
- 隔离目录端到端演练：v1.13.0（未含本修复）→ v1.13.1 首次实测复现「1.5s 内退出并回滚」；修复后重新发版 v1.13.1，再以 v1.13.2 演练包实测检查 → 下载校验 → 退出替换 → 重启 v1.13.2 成功

## v1.13.0 · 2026-12-25

**新增在线更新（app-releases schema 2）：顶栏检查 → 下载校验 → 退出替换 → 失败回滚。**

### 在线更新
- 新增 `在线更新.py`：解析 `Simiely/app-releases` 的 `video-launcher/latest.json`（schema 2），校验 HTTPS、应用标识、渠道、版本、`min_version`、`rollout`、`revoked`、`size`/`sha256`；支持 jsDelivr 清单兜底与国内 GitHub 下载镜像
- 新增 `controllers/update.py`：`UpdateController` 负责检查、下载、校验与替换入口；检查/下载走 `JobRunner`，事件经 `post` 回主线程；退出时取消并拒绝新任务
- 新增 `更新卡.py`：顶栏「检查更新」文字链接；静默检查发现新版后变蓝提示，手动检查展示更新说明/包大小确认框；下载时显示轻量进度弹窗并支持取消；成功后自动退出、替换单文件 exe 并重启，同时关闭本程序拉起的 ComfyUI 服务
- 替换脚本：等待旧进程退出、互斥锁、独占打开 exe 确认释放（兼容单文件引导父进程）、旧 exe 备份、启动观察 1.5s、失败回滚；PowerShell 脚本 UTF-8 BOM + CRLF，使用 `CREATE_NO_WINDOW` 启动
- 只替换 `ComfyUI启动器.exe`，保留 `启动器配置.json`、日志、工作流库与部署目录；下载前检查程序目录可写

### 发版
- `发版.py` 新增 `ComfyUI-Launcher-vA.B.C.zip`（仅含单文件 exe）与 schema 2 `latest.json` 生成，上传到仓库 Release 并回验 digest 后写入 `Simiely/app-releases` 的 `video-launcher/latest.json`
- 新增 `--min-version`、`--notes` 与 `--manifest-only`（清单写入失败时的补救入口）；`--dry-run` 只生成 zip / 清单，不碰 GitHub
- `LinkButton` 增加 `set_text` / `set_fg`，供顶栏更新状态切换

### 验证
- 单测新增：在线更新纯逻辑（版本、清单、安全解压、sha256/镜像、替换脚本、清单生成）、`UpdateController` 路由/取消/失败、发版清单与 app-releases 写入、退出更新确认
- UI 冒烟新增：顶栏更新入口、进度弹窗打开/50% 进度/关闭；全量 unittest、pylint E、check_text、check_ps 与 exe 冒烟通过

## v1.12.0 · 2026-12-25

**A+ 收口：部署模块解耦、后台任务可关闭、空闲探测降耗、UI 细节打磨。**

### 内核与架构
- **部署资源拆分**：新建 `部署资源.py`（清单探测、工作流库与同步、部署根解析，约 300 LLOC）；`部署下载.py` 只保留下载/代理/磁盘/ffmpeg 并作为兼容门面 re-export 原 API；两者均无 D/E 级复杂度函数
- **部署卡不再绕控制器**：`部署卡.py` 移除 `部署下载` 直接依赖与模块级 `CONFIG` 注入；清单盘点走 `self.deploy.inventory()`，启动同步走 `self.deploy.sync_workflows()`
- **JobRunner 可关闭**：新增 `shutdown()` / `closed`，退出时拒绝新任务并返回仍在运行的任务名；`App.on_close` 在清理前先关闭任务入口
- **空闲探测降耗**：服务停止且非本程序启动中时不再每 5 秒调用 `nvidia-smi`，运行时显存改由 `/system_stats` 提供
- 配置保存后的刷新键补齐 `workflow_library_dir`，移除旧的 `comfy_workflows_dir` 分支

### UI 细节
- 新增 `LinkButton`（原生 `tk.Button` 文字链接样式）：`清空`、设置里的 `修改 / 打开` 现在可 Tab 聚焦、回车/空格触发，鼠标悬停与焦点反馈保留
- 新增 `THEME.disabled` 令牌，禁用态文字对比度提高；部署清单弹窗说明与状态字由 7pt 提到 8pt
- 主界面保持深色直角原生 Tk 单页，不重新引入圆角/阴影/装饰层

### 验证
- 159 个 unittest 全部通过（新增 JobRunner 关闭、部署控制器路由、LinkButton 可聚焦、停止态不调用 nvidia-smi、分层守卫）
- `pylint --enable=E` 10.00/10；`check_text.py` 通过；部署下载/资源热点复杂度降到 C 级
- UI 冒烟覆盖设置弹窗与部署清单弹窗；exe 重新打包并通过冒烟

## v1.11.0 · 2026-12-25

**界面彻底减负为原生深色 Tk 单页 + 内核 P0 稳定性修复。**

### 界面
- 删除圆角 Canvas / 阴影 / 装饰色块：`ui/base.py` 移除，`Panel` 改为原生 `tk.Frame` 直角面板，`RButton` 改为 `tk.Button` 薄封装，`ProgressBar` 改为直角 Canvas
- 主界面只保留顶栏（标题 / 刷新 / 设置）、服务卡、工作流卡、环境卡、运行日志与进度；去掉卡片图标、说明文字、重复刷新入口与状态胶囊底色
- 服务状态与部署状态统一使用主题色 token；工作流卡与环境卡等宽并排，日志区吃剩余高度

### 稳定性与内核
- **退出流程**：`on_close` 先完成所有确认再置 `_closing` 并清理；取消退出不会停掉日志心跳或产生副作用
- **子进程登记表**：新增 `ProcessRegistry`，PowerShell / curl / ffmpeg 下载进程统一登记，退出时按进程树清理，关闭后再登记立即终止
- **服务操作异步化**：`start / stop / restart / open_web` 只派发后台任务，`comfy_alive()` 探测与进程操作不再阻塞 Tk 主线程；结果经 `post` 回主线程；增加启动锁与关闭标记，防止退出瞬间重新拉起服务
- **配置原子写**：`save_config` 改为同目录临时文件 + `fsync` + `os.replace`，写入失败不破坏原文件
- **下载代理探测**：`gh_download` 探测大小时传入代理；已知文件大小不再重复探测；下载循环支持 registry 关闭取消

### 验证
- 153 个 unittest 全部通过（新增退出流程、ProcessRegistry、原子配置、下载取消与代理探测回归）
- `pylint --enable=E` 10.00/10；`check_text.py` 通过
- UI 冒烟与图库自检通过；exe 重新打包并通过冒烟（窗口正常打开、tkinter 完整、无崩溃日志）

## v1.10.3 · 2026-12-25

**工作流目录搬到程序自己的 `workflow-library/`，并按模型分文件夹。**

### 布局
- 实体目录：`<deploy_root>/workflow-library/<模型>/`（`FlashVSR` / `SeedVR2` / `MiniMax-H3` / `Kandinsky` / `Z-Image`）
- ComfyUI 侧 `user/default/workflows` 是指向该库的 Windows 目录联接（junction）；ComfyUI 照常读写，启动器卡片与「打开工作流文件夹」直接指向库实体路径
- 本机已迁移：15 份工作流按模型归位；12 份历史 `.bak-en` 移到 `_workflow-backups-20261026/`（ComfyUI 不再看到非工作流文件）

### 代码
- `运行时/工作流.py`：新增 `workflow_library_dir` / `workflow_display_dir`；`scan_workflows` 改为递归扫描，相对路径用 `/`，跳过 `_` / `.` 开头目录
- `部署下载.py`：新增 `MODEL_FOLDERS` / `MODEL_FOLDER_ALIASES`、`ensure_workflow_dir`（目录不存在时自动建库 + `mklink /J`，失败退回普通目录）；内置 UI 模板同步保留模型子目录，manifest 记录库内相对路径；清单说明带「N 个模型文件夹」
- `视频方案启动器.py`：工作流卡显示实体库路径并打开库目录

### 验证
- 129 个 unittest 全过（新增递归扫描、子目录映射、自动建库+联接用例；原同步用例改为模型子目录布局）
- UI 冒烟通过：工作流摘要 15 份全部可打开、路径显示 `workflow-library`、环境摘要 17 / 22
- 真实启动 ComfyUI 0.50.0 查询 `/userdata?dir=workflows&recurse=true&full_info=true`：HTTP 200，返回 15 份，路径形如 `FlashVSR/...`、`Kandinsky/...`
- `verify_deploy.py`：工作流目录「就绪 · 15 份 UI 图（5 个模型文件夹）」

## v1.10.2 · 2026-12-25

**根因修复「工作流目录总是失效」：把内置模板同步与部署就绪判定解耦。**

### 根因
- `user/default/workflows` 是 ComfyUI 的**用户数据目录**，不是由部署脚本生成的产物；但部署清单拿仓库内置 UI 工作流的文件名逐一做存在性判定。
  - 仓库每加/改一份工作流（如 v1.10.0 的 Kandinsky / Z-Image），用户没手动点「恢复」前清单就变红；
  - 用户在 ComfyUI 里重命名、删除、整理工作流后，下次打开又被判缺失；
  - 只有手动点「恢复」才补，而且旧实现同名即跳过、不识别用户改动，无法稳定收敛。
- 历史 v1.7.7 / v1.9.1 都只是针对当时文件格局的补丁，所以同类问题反复出现。

### 修复
- `部署下载.py`：
  - 清单里的「工作流目录」改为只判定**目录是否存在/可读**：目录在即「就绪」，内置模板缺几份只在说明里提示，不再拖红整卡；
  - 新增 `auto_sync_workflows(cfg)` + manifest（`user/default/.launcher-workflows.json`，记录铺入时的源 sha256）：
    只补新增内置模板、更新未被用户改过的内置模板；**不覆盖用户改过的版本、不碰同名用户原件、不复活用户手动删掉的内置件**；
  - `restore_workflows(cfg)`（环境卡「恢复」）保留显式恢复语义：可补回被删的内置件，仍不覆盖用户原件/改动版；新增模板更新计数说明。
- `视频方案启动器.py`：启动 `_bootstrap` 时静默调用自动同步并记录新增/更新数量；同步失败只记警告不阻塞启动。
- 本机实测：升级后新加的 3 份工作流（Kandinsky Flash / 4B、Z-Image）启动同步一次补齐，二次同步 0 新增；工作流目录 15 份 UI 图，环境清单「工作流目录」就绪。

### 验证
- 126 个 unittest 全过（新增 5 条自动同步语义回归：幂等 / 删除尊重 / 用户改动保护 / 未改动模板更新 / 同名原件保护；清单判定改为仅目录缺失才红）
- 本机 `verify_deploy.py`：工作流目录 = 就绪（15 份 UI 图）；`check_text.py` / `repo-kit` 通过

## v1.10.1 · 2026-12-25

**修复点击「升级」时 GitHub 443 连接超时导致底座升级中断。**

### 修复
- `common.ps1`：新增 `Get-GitUrlCandidates`（GitHub 直连 → `ghproxy.net` → `gh-proxy.com`）
  - `Update-GitRepo`：直连 fetch 失败自动换镜像；用显式 refspec 拉全部分支与 tag，任意锁 commit 都能 checkout；`-Latest` 的 `ls-remote` 也用成功的那个 URL
  - `Install-ComfyNode` 与 `00-ComfyUI底座/安装ComfyUI.ps1` 的首次 clone 同样支持镜像回退；克隆成功后 origin 仍写回 GitHub 规范地址
- 日志中的 `fatal: unable to access 'https://github.com/...': Failed to connect ... after 21070 ms` 是本次报错原因；ComfyUI 仓库仍停在 v0.47.3，无半截改动

### 验证
- 临时空仓库实测 `Update-GitRepo` 拉取 kandinsky-image-sr 并正确 checkout 到 `f811922`（分支/tag 全部就位）
- 122 个 unittest、`check_ps.ps1`、Windows PowerShell 5.1 解析、`check_text.py`、`repo-kit` 通过；exe 已重打包为 v1.10.1 并冒烟开窗

## v1.10.0 · 2026-12-25

**环境卡支持「底座升级」与图片模型部署：点启动器就能把 ComfyUI 从 v0.47.3 升到 v0.50.0，并装 Kandinsky / Z-Image。**

### 新增
- `部署清单.py`：`comfy_base` 加 `version=("comfyui_version.py", 正则, "0.50.0")`；新增 3 组（图片公共 / 图片超分 / 图片生成）与 7 项（公共 VAE、Kandinsky 节点、Flash 权重、Flash 配置包、4B 权重、Z-Image 扩散、Z-Image 文本编码器）；总数 15 → 22
- `部署下载.py`：`deploy_inventory` 支持 `version` 门槛与第 4 种状态「待升级」（附「当前 v0.47.3 → 锁 v0.50.0」说明）；新增 `_read_version`
- `部署卡.py`：「待升级」显示琥珀色、大小列 `-`、动作按钮文字改「升级」；启动占位文案改为按 `len(dw.DEPLOY_ITEMS)` 动态生成；说明文案改为适用全部用途分组
- 根仓 `05-KandinskyImageSR/安装KandinskyImageSR.ps1` + `common.ps1` `Install-ComfyNode -SkipRequirements`（节点 `requirements.txt` 是 `.[gguf,convrot]`，改由脚本安装）

### 修复
- `00-ComfyUI底座/安装ComfyUI.ps1`：已有底座且 commit 与 `versions.json` 锁值不一致时，先拒绝运行中的服务，再切到锁 commit 并重装依赖（此前只有 `-Latest` 才会更新，启动器点按钮无效）

### 验证
- 122 个 unittest 全过（新增版本门槛 / 版本文件缺失 / 清单与 versions.json 一致 / 多文件 hf 清单等 5 条）
- `verify_deploy.py` 本机盘点：`comfy_base` 待升级 + 新 7 项缺失提示符合预期（13/22 就绪）
- `tools/check_ps.ps1`、Windows PowerShell 5.1 解析器、`tools/check_text.py`、`repo-kit` 全过；exe 已重新打包
- 真实升级 / 权重下载 / 出图尚未在本机执行（由用户点启动器完成）

## v1.9.2 · 2026-12-05

**代码减负：删掉没有入口的控件与 HTTP 写入能力，界面不变。**

### 移除
- `ui/controls.py` 删除 `NavItem` / `Dropdown` / `ChipRow` / `CheckBox`（237 行）；
  主界面 v1.9.0 起已没有导航、下拉、胶囊、复选框
- `ui_kit.py` 同步删除四个导出；控件陈列页与分层测试同步收缩
- `运行时.基础` 删除 `http_post_json()` 与 `ps_quote()`（启动器不再向 ComfyUI POST，也不再拼 PowerShell 命令）
- `部署卡.py` 删除只写不读的 `_deploy_cells` / `_deploy_scroll` / `_deploy_cv`

### 验证
- 121 个 unittest、`smoke_ui`、`gallery_ui --selftest`、`pylint --enable=E` 全过
- 界面与 v1.9.1 完全一致（工作流 12 份、环境 15/15）

## v1.9.1 · 2026-12-05

**修复「环境」卡误报「工作流目录」缺失。**

### 修复
- 部署仓库里只有 API 图（11 份）和画布原件（2 份，部署时排除），`workflow_files()` 返回空，
  清单把「工作流目录」直接判成缺失 —— 即使 ComfyUI 目录里 12 份 UI 图都能打开
- 现在源仓库没有可铺的 UI 图时，改以 **ComfyUI 工作流目录里实际可打开的 UI 图**为准：
  有就判就绪并显示份数，源和目录都没有才判缺失
- 本机实测：就绪 14 / 15 → **15 / 15**，环境卡不再出现「待处理：工作流目录」

## v1.9.0 · 2026-12-05

**定位收敛为「启动器」：去掉批量任务与三引擎工作台，整窗变成单页四块卡。**

### 界面
- 单页布局：顶栏（品牌 / 版本·显存 / 设置）→ 服务卡 → 工作流卡 + 环境卡 → 运行日志
- 服务卡只留三个动作：启动 / 重启、打开网页、停止服务
- 工作流卡显示目录、`N 份 · 全部可打开`、打开工作流文件夹、刷新
- 环境卡显示 15 项部署摘要、待处理项、查看并处理、刷新
- 设置收进右上角弹窗（`SettingsList`），不再常驻左栏
- 窗口 900×700，最小 820×620；日志吃剩余高度

### 移除
- 批量任务整条链路：`controllers/tasks.py`、`ServiceController` 的批量入口、FlashVSR / SeedVR2 引擎卡与「开始批量任务」
- 三引擎导航、引擎页、`ui/engine_forms.py`、`提示词.py`
- 工作流下拉、工作流详情盒（`WorkflowDetail` / `WF_DETAIL_H`）与备注 / 选择逻辑
- 内置工作流清单 `WORKFLOWS`；工作流控制器只保留扫描与格式判断

### 保留
- 服务启停 / 重启 / 打开网页、5 秒状态探测、显存与版本显示
- 工作流目录扫描（`N 份 · 全部可打开`）、打开文件夹、拖 JSON 进画布
- 15 项部署检查与安装 / 恢复、日志落盘、崩溃日志、DPI 缩放
- 119 个 unittest、`smoke_ui` 全过

## v1.8.2 · 2026-12-05

**恢复批量任务入口：FlashVSR / SeedVR2 引擎卡重新有「开始批量任务」按钮。**

### 修复
- v1.8.0 去推送时把批量脚本入口一并删了；本次只恢复本地批量任务，不恢复任何推送
- FlashVSR：放大倍数（2x / 3x / 4x）+「开始批量任务」→ 跑 `02-FlashVSR/批量放大.ps1`
- SeedVR2：目标短边（720 / 1080 / 1440）+「开始批量任务」→ 跑 `03-SeedVR2/批量放大.ps1`
- 批量任务与上方 ComfyUI 工作流下拉互不影响；任务运行中按钮自动禁用，日志/进度条沿用原通道

## v1.8.1 · 2026-12-05

**去掉右栏工作流模块：工作流只在引擎卡里选，不再单独占一栏。**

### 界面
- 删除右栏「选择 / 加载工作流」整卡（下拉、节点详情、备注、加载 .json、刷新按钮）
- 工作流选择只保留在每个引擎卡顶部；下拉下方一行显示「内置 N 套 · 目录 N 个」或「N 节点」，右侧带「刷新」文字链
- 「工作流文件夹」按钮移到服务卡，与启动 / 打开网页 / 停止服务同排等大，任何引擎下都能点
- 删除「工作流选择在右栏 ↑」提示与右栏描边闪烁；切引擎时下拉自动恢复当前选中
- 删除「加载 .json」入口（工作流统一放 ComfyUI 工作流目录，拖进画布即可）

## v1.8.0 · 2026-12-04

**去掉所有推送功能：启动器只做服务、配置、部署与工作流管理，运行统一在 ComfyUI 左下角「工作流」里。**

### 移除
- 引擎卡的「推送 / 运行 / 加入队列」按钮与右栏对应动作全部删除；启动器不再向
  ComfyUI `/prompt` 提交任何任务、不再建队列、不再预检与转换工作流
- 画布桥接整条链路删除：`桥接资源.py`、`pending.json`、`video-launcher-bridge`
  自动安装、`load_to_comfy` / `install_bridge` / `bridge_ready` 全部移除
- UI→API 转换与素材注入（`ui_to_api` / `apply_*` / `stage_video` / 抽首帧 /
  `object_info` 预检）一并删除，启动器不再连 ComfyUI 读节点定义
- `WorkflowController` 只保留扫描 / 选择 / 读取 / 备注

### 工作流
- 工作流卡新增整行「打开工作流文件夹（拖进 ComfyUI 画布）」：直接打开
  `<ComfyUI>/user/default/workflows`，把 `.json` 拖进 ComfyUI 画布即可使用
- 部署「恢复」只铺 **UI 格式** 工作流（画布能直接打开），不再加 `[API] ` 前缀、
  同名已存在则跳过；API 图不铺、不参与清单判定
- 本机工作流目录里 16 份画布打不开的 API / 坏图移到 `E:\VideoUpscale\api-workflows-backup`，
  目录只留 12 份可打开的 UI 图

### 验证
- 133 个 unittest 全过（推送 / 预检 / 转换相关用例随功能删除）
- 实测：启动器可正常构造；选中 `FlashVSR-放大2x-提速.json` 显示 5 节点；
  「打开文件夹」能打开工作流目录

## v1.7.14 · 2026-12-04

**推送 = 拖入：新增「推到画布」按钮，只加载不执行、不碰素材。**

### 修复
- “推送”一直被执行语义占着：点它必然走 `/prompt`，图内路径失效就 400。
  拖入 ComfyUI 只是加载，本来和素材无关
- 引擎卡（FlashVSR / SeedVR2）按钮拆成两个：
  **推到画布**（桥接扩展载入画布，和拖入一样，不执行、不问素材） / **运行放大**（才涉及素材）
- 右栏动作同步改名：`推送到画布` / `运行` / `加入队列`，不再出现“推送到 ComfyUI”这种
  容易被理解成“拖入”的命名
- 素材失效弹框只属于「运行」；「推到画布」永远不问素材
- 日志措辞改为“已运行 / 提交失败”，与“已发送到画布”区分

### 实测（真实 ComfyUI + 桥接扩展）
- 选 `FlashVSR-放大2x-提速.json`、不选素材、点「推到画布」：
  `pending.json` 写入 → `GET /video_launcher/pending` 取到完整 UI 图 → 无 `/prompt`、无 400
- 运行路径不变：图内路径有效直接跑；失效且未选素材时弹框（v1.7.13）

## v1.7.13 · 2026-12-04

**图内素材失效时，推送前直接弹文件选择（等同在 ComfyUI 里点素材按钮）。**

### 修复
- 针对“图里路径死了 → 点推送 → 400”的死循环：扫描件工作流在**没选素材**且
  图内绝对路径不存在时，推送前弹视频选择框（主线程，父窗口为本程序）
- 选了 → 替换并照常推；取消 → 不推，日志说明原因（不发任何请求）
- 图内路径有效 → 不弹，原样推送（保持“拖入即用”）
- 内置方案（有 `active_wf`）不走这条，仍由 `pick_api` 的 有声/无音轨 逻辑处理

### 实测（真实 ComfyUI）
- `FlashVSR-放大2x-提速.json`（图内 D:\… 失效）：弹框选素材后 success，640×480
- 同一张图取消选择：零请求、零 400，日志「已取消推送」
- 图内路径有效且不选素材：不弹框，原样推 success，640×480

## v1.7.12 · 2026-12-04

**推送回归“拖入即用”：没选素材时按图内路径原样推，不再拦。**

### 修复
- v1.7.11 的硬拦矫枉过正：把工作流拖进 ComfyUI 本来就不需要选素材，图内路径
  就是它的参数。启动器不该在推送阶段替用户做数据前提的决定
- 现在：素材框为空 → 原样推送（日志提示图内路径是否存在）；选了素材 → 替换
- 路径失效只警告、不拦；ComfyUI 的 `VALIDATE_INPUTS` 会给出同样结论
  （实测原样推 `FlashVSR-放大2x-提速.json` → 400 `Invalid file path`，与拖入后运行一致）
- 结构问题（缺必填 / 断链 / 未装节点 / 子图 UUID）仍硬拦——那是图本身坏了
- 预热文案改为「结构已就绪」，不再承诺“可直接推送”

### 实测（真实 ComfyUI）
- 图内路径失效、未选素材：原样推送 → 400，日志先给出「图内素材不存在」提示
- 同一张图选了素材：success，成品 640×480
- 把图内路径改成有效文件后不选素材：原样推送 → success（等价拖入）

## v1.7.11 · 2026-12-04

**没选素材时不再拿图里的旧路径硬推 —— 这就是那两次失败的原因。**

### 修复
- 根因：`api_for` 只在「选了素材」时才查素材节点；素材框为空时原样推图。
  `VHS_LoadVideoPath` 用图内示例路径 → `Invalid file path` 400；
  `WBLongVideoUpscale` 用旧路径 → 运行时 `找不到视频文件`
- 图里需要素材（`VHS_LoadVideoPath` / `LoadVideoPath` / `LoadVideo` /
  `WBLongVideoUpscale`）且没选视频时：图内路径都存在才沿用（日志注明），
  否则直接拦下并点名不可用的路径
- `validate_prompt` 增加绝对路径素材的存在性检查（对齐 VHS `VALIDATE_INPUTS` 口径）

### 实测（真实 ComfyUI，复现用户那两份图）
- 没选素材：两份都被拦下（提示图内路径 `D:\261004\demo\261005x01.mp4` /
  `E:\VideoUpscale\input\test_720p_2s.mp4` 不可用）
- 选素材后：长视频 success（640×480）；有声素材 success（640×480 + aac 音轨）
- 176 unittest 全过

## v1.7.10 · 2026-12-04

**长视频单节点方案真正可推：默认值补齐 + 输出节点识别 + 素材绑定。**

### 修复
- 服务端不补必填输入：旧 API 图缺 `keep_segments`（WBLongVideoUpscale）直接 400。
  新增 `apply_defaults()`，推送前按 object_info 的 `default` 补齐；连线类必填没有
  默认值，仍由 `validate_prompt` 点名
- 「有没有保存节点」不再只认 4 个硬编码类：object_info 标 `output_node` 的第三方节点
  （WBLongVideoUpscale 自己写成品）同样放行
- `WBLongVideoUpscale.video` 加入素材替换表，长视频方案直接用界面选的视频

### 实测（真实 ComfyUI）
- A/B 对照：同一份旧图原样提交 → **HTTP 400**（`details=keep_segments`）；经启动器
  补默认值后 → **HTTP 200 + success**
- UI 画布与部署的 `[API]` 旧图都预检 PASS（各补 1 处默认值）
- 真实推送 `[API] FlashVSR-长视频2x-自动分段.json`：success，成品
  `e2e-test-2s_upscaled_x2.mp4` 250 KB，ffprobe **h264 640×480**
- 工作流目录 28 份逐份预检：**28 PASS / 0 FAIL**；172 unittest 全过

## v1.7.9 · 2026-12-04

**修 v1.7.8 预检的两处误伤，并让 VHS 老画布真正能推。**

### 修复
- V3 动态槽误判：`COMFY_AUTOGROW_V3`（ComfyMathExpression 的 `values`）没有逐槽定义，
  连线以 `values.a` 下发。预检只认扁平键，会把能跑的 MiniMax T2V/I2V 判成
  「缺必填 values」——现在带点同名前缀即视为已给
- VHS 老画布丢连线：`widgets_values` 是 `{名字: 值}` 的老序列化图，转换时按名映射
  部件值后直接返回，`images` / `video_info` 这类连线全丢（`VHS_VideoCombine`
  缺 `images` → 400）。现在部件值按名映射、连线照写且优先

### 实测（真实 ComfyUI，本机工作流目录 26 份逐份预检）
- 24 份 PASS；仅 `FlashVSR-长视频2x-自动分段`（单节点，无保存节点）按设计拦下
- 真实推送老序列化 `FlashVSR-放大2x-提速.json`：入队 success，产物 640×480 h264
- MiniMax T2V/I2V（画布与 `[API]` 两份）预检 PASS
- 新增 4 例单测（V3 动态槽 2 + 老画布字典部件 2）

## v1.7.8 · 2026-12-04

**推送前按 `/object_info` 预检，把 ComfyUI 的 400 变成能照做的提示。**

### 新增
- `validate_prompt(api, info)`：逐节点比对 `/object_info`，报「缺插件 / 缺必填输入 /
  连线指向不存在的节点」；已知残次品 `VHS_VideoCombine` 缺 `images` 就是被它先拦下的
- `fetch_object_info(cfg)`：走 NO_PROXY，避免系统代理把 127.0.0.1 代理成 502
- object_info 有几十万字符，控制器按 URL 缓存 120 秒，只在首次推送时拉

### 实测（真实 ComfyUI，非模拟）
- FlashVSR 2x：320×240/2s 测试片 → 入队 `success`，产物 640×480 h264（倍数生效）
- 坏图对照：删掉 `images` 的 `VHS_VideoCombine` 被预检拦下，日志点名缺哪个输入
- SeedVR2：原生 `LoadVideo` 图预检 PASS，素材自动放进 `ComfyUI/input`
- 顺带清掉 ComfyUI 工作流目录里 5 份旧弃用副本（含 3 份 `VHS_VideoCombine` 残次品）

## v1.7.7 · 2026-12-04

**修复部署卡「工作流目录缺失」误报。**

- 根因：`workflow_files()` 把 `workflows/SeedVR2-画布原件/` 里的 2 份 UI 格式原件
  也当成待部署项，要求 ComfyUI 里存在 `[API] seedvr2_*.json`，永远凑不齐
- 画布原件只供「加载到画布」参照，不该加 `[API]` 前缀铺进工作流目录
- `SKIP_WORKFLOW_DIRS` 增加 `SeedVR2-画布原件`；部署卡恢复「就绪」
- 测试 +1（画布原件目录不参与部署），共 160 例

## v1.7.6 · 2026-12-04

**修正推送守卫：文生视频放行，残缺片段才拦。**

- 上一版"找不到素材节点就拦下"会误伤 T2V（本来就没有 LoadVideo/LoadImage）
- 现在分两种：有保存节点 → 按图内设置直接推（T2V）；连保存节点都没有 → 判为残缺片段并拦下
- 新增 `API_SAVE_CLS`；补 2 例测试（T2V 放行 / 残缺片段拦下）

## v1.7.5 · 2026-12-04

**工作流清单跟着左侧导航走；子图实例自动换用同名 API 版本。**

### 界面
- 工作流下拉按左侧引擎过滤：内置方案看 `engine`，扫描到的按文件名判断
  （FlashVSR / SeedVR2 / MiniMax），手动「加载 .json」的始终可见
- 切引擎后原选择不属于新清单时自动清空，不再出现"左导航选了 SeedVR2、
  下拉里还是 FlashVSR 图"

### 推送
- 画布导出的**子图实例**（节点类型是 UUID）以前会报"认不了的节点…请在 ComfyUI 里展开"；
  现在自动在 `workflows/` 找同名 API 版本并改用，日志提示换了哪份
- 找不到同名 API 版本才保留原提示

## v1.7.4 · 2026-12-04

**修复工作流推送经常失败：支持原生 `LoadVideo`。**

### 根因
- `workflows/` 下 18 份图里有 8 份（全是 SeedVR2）用原生 `LoadVideo`，它只认
  ComfyUI `input/` 下的**文件名**，而旧代码只认吃绝对路径的 `VHS_LoadVideoPath` /
  `LoadVideoPath`
- 认不出时旧逻辑「沿用图内原路径」硬推 —— 实际跑的是图里写死的示例素材，
  多数情况干脆 400，所以表现为"经常不成功"

### 修复
- 新增 `stage_video()`：推送前把素材放进 `ComfyUI/input`（同盘硬链接，跨盘才复制，
  同名同大小视为已就位）
- `apply_input()` 支持原生 `LoadVideo`（填文件名）与原有的绝对路径两类
- 图里一件可替换素材节点都没有时**直接拦下**并列出支持的节点类型，不再拿示例素材硬推
- 测试：新增 4 例（文件名语义 / basename 回退 / 放入 input / 素材缺失）

## v1.7.3 · 2026-12-04

**高级参数直接摆回卡片，输出目录可浏览选择。**

### 界面
- 去掉「高级」弹窗：倍数 / 短边、输出目录都是卡片内可见的两行
- 输出目录带「浏览…」：选 ComfyUI output 下的目录会自动转成相对前缀；
  选到别处则只取目录名并提示
- 其余行为不变：默认「跟随」，手动改了才写回工作流 JSON

## v1.7.2 · 2026-12-04

**「高级」改成改写工作流参数，不再暴露批量脚本的模式 / 编码。**

### 界面
- 「高级」改成**弹窗**（卡片内只留一个按钮），避免展开后撑爆卡片高度
- FlashVSR：高级 = 放大倍数（跟随 / 2x / 3x / 4x，写回图里的 `scale`）+ 输出子目录
- SeedVR2：高级 = 目标短边（跟随 / 720 / 1080 / 1440，写回 `resolution`）+ 输出子目录
- 去掉「模式 / 编码格式」「档位」，批量回退改用固定默认值（tiny / h264 / 16g）
- 所有项默认「跟随」，只有手动改了才覆盖工作流 JSON；输出子目录留空同样跟随原设置

### 代码
- `运行时/工作流.py`：新增 `apply_keys()`（按键名覆盖，跳过连线）与
  `apply_output_dir()`（换 `filename_prefix` 前缀、保留文件名）
- `controllers/workflow.py`：`push()` 增加 `overrides` / `out_dir`，在素材替换后、提交前改写
- `视频方案启动器.py`：`_push_wf()` 透传改写；`run_flashvsr` / `run_seedvr2` 按「跟随」判断
- 测试：`tests/test_workflow.py` 补 `TestApplyKeys` / `TestApplyOutputDir`

## v1.7.1 · 2026-12-04

**引擎卡改为「工作流优先」。** 跑工作流的人不必再被模式 / 倍数这些批量参数挡住。

### 界面
- FlashVSR / SeedVR2 卡片顶部新增「工作流」下拉，与右栏共用同一份清单
  （内置方案 + `workflows/` 目录扫描 + 手动加载的 .json），两边双向同步
- 原来的「模式 / 放大倍数 / 编码格式」「档位 / 目标短边」收进「高级」折叠，默认收起；
  只有**没选工作流**时才走批量脚本，参数照旧生效
- 「运行放大」：选了工作流 → 直接推送它（倍数 / 编码由 JSON 决定，素材自动替换首帧或视频路径）；
  没选 → 保持原批量行为

### 代码
- `ui/engine_forms.py`：新增 `_wf_row()`；两张表单返回 `{wf, adv, ...}`，
  「高级」用 `pack(before=run)` 保持装箱顺序
- `视频方案启动器.py`：新增 `wf_picker()` / `_on_card_wf_select()` / `_workflow_selected()` /
  `_sync_wf_values()`；`run_flashvsr` / `run_seedvr2` 增加工作流分支

## v1.7.0 · 2026-12-04

**三包拆分（controllers / ui / 运行时）+ 应用图标。**

### 结构
- `运行时.py`（1384 行 / 非空 1177）→ `运行时/` 包：`基础` / `日志` / `配置` / `环境` / `进程` / `工作流`；
  `__init__.py` 显式再导出全部旧名字，`import 运行时 as rt`、`from 运行时 import x` 不变
- `ui_kit.py` → `ui/` 包：`base` / `containers` / `controls` / `data` / `dialogs` / `engine_forms` / `theme` / `widgets/`；
  `ui_kit.py` 只做兼容门面，旧调用点不动；新增控件画廊 `tests/manual/gallery_ui.py`
- 新增 `controllers/`（jobs / service / deploy / tasks / workflow）与 `state.py`；删除 `服务面板.py`，
  服务与批量任务分别由 ServiceController / TaskController 接管；分层守卫 `tests/test_layering.py` 收紧
- 依赖单向：主程序 → controllers / ui / 运行时 → 纯数据模块；三个包都不 import 业务装配代码

### 应用图标
- 新增 `assets/launcher-icon.svg`、`launcher.png`、`launcher.ico`（16/24/32/48/64/128/256）
- `ui/branding.py`：源码与 PyInstaller 单文件两种路径都能定位图标；缺失或 Tk 不认时静默跳过
- `VideoLauncher.spec`：`icon=` 设置 exe 图标，`datas` 把 ico 带进单文件包
- 新增 4 篇问题记录并更新索引（16px 图标 / Temp 遮蔽标准库 / onefile 父 PID / PrintWindow 全黑）

### 性能
- 本机两次 13 轮冷进程采样（HEAD → 当前）：`import 运行时` +0.6~3.8ms；启动器完整 import +4~7ms；
  建窗完成 +15~17ms（约 +3~3.5%）；模块数 194→218。相对服务启动 / 模型加载的秒级耗时可忽略

### 验证
- 145 个 launcher 用例、13 项 UI 冒烟、`verify_deploy` 15/15、VisualEnhancer 20 例全部通过
- 截图内容区 `content bbox None`；`check_text.py` / `repo-kit` / `check_ps.ps1` 通过
- PyInstaller 构建成功，打包 exe 启动正常、标题栏显示新图标

## v1.6.2 · 2026-10-30

**修「恢复」撞名毁画布原件的隐患（问题 3/4）+ 日志默认落盘 + 体检脚本瘦身。**

### 修正
- **`restore_workflows` 铺出的 API 图加 `[API] ` 前缀**：ComfyUI 工作流目录里的同名文件是
  **画布原件**（UI 格式，如 I2V 那份 69 KB），仓库里是 **API 图**（同名、6.9 KB）。原实现
  「已存在就跳过」其实是一种保护 —— 目录被清空后点一次「恢复」，API 图就会顶替画布原件
  的名字，之后「加载到画布」打开的是一张空图，且无任何报错。`deploy_inventory` 的判定
  同步认前缀名；跳过 `_弃用-工作流/` 子目录（真跑时曾把 5 份弃用件也铺进去，已过滤）。
  **本机已执行**：11 个 `[API] ` 图铺入，4 个画布原件 md5 逐字节未动。
- **`log_to_file` 默认开**：排障靠日志，原来默认关，出问题只剩内存里最后 2000 行。
  新增 `运行时.prune_logs`：启动时清掉 7 天前的旧 `运行-*.log`（只删这个前缀，别的文件不碰）。
  `启动器配置.json` 写 `"log_to_file": false` 可关。

### 修正（文档/脚本）
- **`verify_deploy.py` 瘦身**：与 `tests/test_deploy.py` 重复的断言删掉，只留本机盘点（默认）
  和 `--remote` 远端对账 —— 两边重复维护早晚会漂。
- **文档去重**：根 `CHANGELOG` 的 v1.12.0~v1.13.1 三条压缩成指针（详情在 launcher/CHANGELOG）；
  两份 AGENTS 基线行只保留最近三条，更早的搬进 `docs/版本历史.md`。

### 验证
- 59 个用例全绿（新增 4 条恢复用例：带前缀 / 画布原件一字节不动 / 幂等 / 清单判定认前缀名，
  9 条配置一致性用例）；`pylint -E` 10.00/10；vulture 零输出；`check_text.py` 通过。
- `verify_deploy.py --remote`：7 个权重与远端一致（0 漂移）；本机 15/16（仅缺 Video2X，按用户决定不装）。

## v1.6.1 · 2026-10-30

**发版流程补上用例门槛、把两个手动冒烟脚本收编、给两套路径配置加一致性提示。**

### 新增
- **`发版.py` 新增「用例必过」步骤**：打包前先跑两套用例（启动器 55 + VEHelper 17），
  失败即中止发版。两套都**不依赖 tkinter**，总耗时 0.6 秒，任何 python 3.12+ 都能跑。
  ⚠️ VEHelper 那套必须在该子目录下跑（`import vehelper` 是包相对导入），
  在仓库根跑会 `ModuleNotFoundError` —— 已写进脚本注释。`--skip-tests` 可跳过（不建议）。
- **`tools/check_text.py`**：手动跑的仓库文字规范检查 —— `.ps1` 必须带 BOM、index 里不得存
  CRLF（`python tools/check_text.py`）。原本配给 GitHub Actions，但改 workflow 文件要求 PAT 带
  `workflow` scope（手上 token 只有 `repo`），CI 未启用；脚本本身在本地照样有用。
- **`launcher/tests/manual/`**：两个必须真开窗口的冒烟脚本从 `_audit/`（gitignore）收编 ——
  `smoke_ui.py`（真建 App + 9 条断言 + 截图）、`smoke_exe.py`（按窗口标题确认 exe 开窗）。
  它们是"mixin 没接上"和"假发版"唯一能当场抓住的手段，文件丢了就得重踩坑。
- **两套路径配置的一致性提示**：`运行时.ps_config_paths` 读 `common.ps1` 顶部的
  `$Global:UPSCALE_ROOT` / `UPSCALE_IO`，`config_drift_lines` 与 `CONFIG` 比对，
  不一致时在启动自检末尾补一行 `[注意] …（脚本装到 A，启动器却去 B 找）`。
  **只提示、不改任何一边** —— 谁是权威由用户决定。两套配置平时一致，这条就安静不出现。

### 验证
- 55 个用例全绿（新增 9 条 `test_config.py`，含"前缀相同但不是子目录不算一致"的反例）；
  `pylint -E` 10.00/10；vulture 零输出。
- 本机实跑：`ps_config_paths` 正确读出 `C://AI` / `E://VideoUpscale`，两套一致 → 无提示，
  `startup_lines` 仍是 6 行；`check_text.py` 报 11 个 `.ps1` 全带 BOM、index 无 CRLF。
- 两个手动脚本在新路径实跑 PASS（`就绪 15/16`、exe 标题 `ComfyUI 启动器 v1.6.0`）。

## v1.6.0 · 2026-10-30

**工程收口：补测试、把发版收成一条命令、给部署清单加远端对账。用户可见行为不变。**

### 新增
- **`launcher/tests/`（46 个用例，纯标准库 unittest）**：日志文本（`human_size` 口径、
  `progress_pct` 反例、`strip_ansi`、`log_level`/`tag_for`）、部署清单（`expect`/`sha256` 元组归一、
  `hf_paths_of` 覆盖、`deploy_inventory` 三态、`proxy_for` 策略、`disk_check` 体积求和）、
  工作流（格式识别、节点计数、换素材、按类名覆盖、读取容错）。
  **不依赖 tkinter**：`python -m unittest discover -s tests` 在无 GUI 的解释器上 0.6 秒跑完。
- **`launcher/发版.py`**：一条命令 = 前置检查（工作区干净 / HEAD 已推送 / `APP_VER` 匹配）→
  打包（清残留进程、强制覆盖 `TCL_LIBRARY`、体积 >12 MB 且日志含 `pyi_rth__tkinter` 双判据）→
  整包 zip → 建 tag ref → 建 Release → 传资产。支持 `--dry-run` / `--skip-build`。
  发版说明直接从本文件对应版本段抓取，不手抄。
- **`verify_deploy.py --real` / `--remote`**：前者按 `启动器配置.json` 盘点本机，
  后者用 ModelScope 文件列表（一次请求拿到 Size+Sha256）与清单 `expect`/`sha256` 对账。

### 修正
- `verify_deploy.py` 的样例输出现在显式标注**【假环境】**：那段清单来自临时目录里的假
  `comfy_dir`（用于状态机断言），以前长得跟真机盘点一模一样，容易被读成「本机缺 13 项」。
- `部署清单.py` 新增可选字段 `hf_path`。「check 去掉 models/ 前缀 = 仓库内路径」这条推导
  只对 H3 成立；SeedVR2 的权重在仓库**根目录**、本地却在 `models/SEEDVR2/` 下，
  照推导做单文件下载会 404。这是 `--remote` 第一次跑就报「远端无此文件」暴露出来的。
- `w_seedvr2_fp8` / `w_seedvr2_vae` 补 `hf_path` + `sha256`（ModelScope API 原值），
  远端对账从此覆盖 7 个权重文件（当前 0 漂移）。动作优先级仍是「安装 > 恢复 > 下载」，界面行为不变。

### 验证
- 46 个用例全绿（python 3.13，无 tkinter）；`pylint --enable=E` 10.00/10；vulture 零输出。
- `verify_deploy.py --real --remote`：本机 **15 / 16**（仅缺 Video2X）、7 个权重全部一致。
- `发版.py --dry-run`：前置检查 → 打包 13.34 MB（tkinter 双判据通过）→ zip 13.44 MB，未触碰 GitHub。

## v1.5.0 · 2026-10-30

**新：把交接清单 §9 的最后两项落地 —— 模块规模回到阈值内（拆分 `部署卡.py` / `部署下载.py`）、体积口径统一到 10⁹；顺带修掉"代理不分源"的下载隐患。**

### 变更
- **模块拆分（§9 第 4 项）**：`视频方案启动器.py` 与 `运行时.py` 双双超 1000 行已挂账半个多月。
  - 新增 `部署卡.py`（App 的 mixin，387 LLOC）：`_build_deploy_card` / `_deploy_action` /
    `_refresh_deploy` / `_install_deploy` / `_restore_deploy` / 三个 `_run_deploy_*` /
    `_deploy_item_progress` / `_set_deploy_row`，连同只有它在用的 `_size_text` / `_clip_text`。
    接法照 `服务面板.py`：`部署卡.CONFIG = CONFIG` 注入同一个字典，App 改成
    `class App(服务面板.服务面板, 部署卡.部署卡)`。
  - 新增 `部署下载.py`（442 LLOC）：从 `运行时.py` 切出"联网与部署"整块 ——
    部署清单探测（`deploy_inventory` / `path_size` / `workflow_files` / `restore_workflows`）、
    ModelScope/hf-mirror 分段并行下载（`hf_pull` / `_parallel_download`）、
    GitHub 镜像回退（`gh_download`）、ffmpeg 内置安装（`install_ffmpeg` / `ffmpeg_capable`）、
    磁盘预检（`disk_free` / `disk_check`）与代理策略。
  - 结果（radon raw LLOC）：主文件 **1227 → 856**、`运行时.py` **1188 → 753**、
    `部署卡.py` 387、`部署下载.py` 442 —— 六个模块全部 < 1000。
    MI：`部署卡` / `部署下载` / `服务面板` 均 A，主文件与 `运行时` 为 C（拆分前主文件也是 C）。
  - 依赖仍单向：主程序 → 部署卡 → 部署下载 → 运行时 →（ui_kit / 纯数据模块）。
    `部署下载` 只从 `运行时` 借 `NO_WINDOW` / `human_size` / `workflows_dir` 三个基础件。
- **体积口径统一到 10⁹（§9 第 3 项）**：`运行时.human_size` 原用 `n / 1024³` 却打印 `GB`，
  与 AGENTS「1 GB = 10⁹ 字节」的约定相反，也与手册/HF 页面上的数字对不上。
  现改为 KB/MB/GB 走 10³/10⁶/10⁹，小于 1 KB 显示 `B`（原来一律显示 `0 KB`）。
  界面读数随之变大 7%：H3 扩散模型 **19.53 GB → 20.97 GB**、SeedVR2 3B **3.16 → 3.39**、
  VAE **0.47 → 0.50**、双 VAE **2.62 + 0.56 → 2.81 + 0.61**、LoRA **1.82 → 1.96**、
  FlashVSR 权重 **6.47 → 6.95**。`部署清单.py` 的 5 处 `desc` 同步改正（§9 只记了 1 处），
  文件头补了口径说明防复发。
- **代理按源分治（20 GB 整链实测暴露的真问题）**：`hf_pull` 原来把 `effective_proxy()` 的
  Clash 代理套到**所有**源上，包括国内 CDN。实测同一文件 ModelScope 8 段直连 98.4 MB/s、
  经代理 3.3 MB/s（差 30 倍），正是"20 GB 从来没跑完"的直接原因。
  新增 `proxy_for(source)`：`ModelScope` 直连，`hf-mirror` / GitHub 才走探测到的代理；
  `HF_PROXY=http://…` 仍对两个源都生效、`=none` 全部直连。`_probe_total` 也接受 `proxy`
  参数（否则 hf-mirror 直连探测会十几秒读不到响应头，被误判成"文件不存在"）。
  启动日志改为 `（自动探测：Clash http://127.0.0.1:7890；ModelScope 仍直连）`。

### 验证
- `py_compile` 九个模块全通过；`pylint --enable=E` 只剩**拆分前就有**的
  `视频方案启动器.py:659 E0203`（`self.mm_prompt` 先读后定义，备份文件同样报，非本次引入）；
  拆分过程中它抓出并修掉了 3 个 import 期看不见的真错误（`部署卡` 缺 `subprocess` /
  `strip_ansi`，`部署下载` 缺 `workflows_dir`）。
- `vulture --min-confidence 80` 零输出；`radon cc -a` 平均 **B（5.17）**，173 个块。
- 界面冒烟（真建 Tk + 真建 App）：`_audit/smoke_ui.py` 9 项断言全过 —— App 继承到部署卡方法、
  部署卡与主程序共用同一个 CONFIG、清单 16 项（就绪 15 / 16，缺 Video2X）、日志能进日志区、
  `human_size(20970379616) == "20.97 GB"`；截图确认左栏「缺失与部署」显示 `就绪 15 / 16` +
  `待处理：Video2X`，无重叠/裁切。
- `verify_deploy.py` 16 项结构自检全 PASS。

### 发版产物
- `ComfyUI-Launcher-v1.5.0.exe` —— 单文件启动器（13,334,821 B，含 `pyi_rth__tkinter`）
- `video-upscale-deploy-v1.12.0.zip` —— 整包（78 条目，含 `launcher/ComfyUI启动器.exe`）
- Release：<https://github.com/Simiely/video-upscale-deploy/releases/tag/v1.12.0>

### 未闭环
- **20 GB 级整链仍未跑完（§9 第 1 项）**：本次跑到 1.16 GB / 5% 时按用户要求停止。
  已验证「探测总长 → 8 段并行 → 进度回调 → 旁路暂存（`.download`）」；未验
  「8 段合并成 20 GB 单文件 → sha256 收尾 → 原子改名落位」（这三段在 2.62 GB 那次验过）。
  实测环境：本机当前所在网络对 ModelScope 约 3.3 MB/s 上限（单连接 3.5、8 段合计 3.33、
  经 Clash 3.5，且无 Clash TUN），全程约需 100 分钟。
- Video2X 一键安装端到端、ffmpeg 首次安装整链仍未实测（§9 第 2 / 7 项）。
- 代理探测的 UI 徽标（§9 第 5 项，可选）未做。
- 本次未重新打包 exe（发版前需按 AGENTS 的 `TCL_LIBRARY` / `TK_LIBRARY` 姿势打包并冒烟）。

## v1.4.0 · 2026-10-27

**新：把 `docs/交接-缺失下载部署.md` 剩下的 P1/P2 落地 —— 磁盘预检、ffmpeg 一键装、torch/CUDA 自检、代理自动探测、清单项内进度、GitHub 镜像回退。**

### 变更
- **磁盘预检（P2）**：`运行时.disk_free` / `disk_check`。安装与下载动作先查目标盘，不够就在日志里说清「只剩 X / 需要 Y」并拦下，不跑到一半才失败。需要体积取 `expect` 之和；脚本类用新增的 `install_bytes`（Video2X 600 MB、ffmpeg 200 MB）；体积未知的项 `need=0` 直接放行，不假装知道。
- **ffmpeg 一键装（P2）**：新增内置安装器 `运行时.install_ffmpeg`（BtbN win64-gpl → 解出 `ffmpeg.exe` + `ffprobe.exe` → 能力探测 rawvideo / libx265）；部署清单 ffmpeg 项从「需手动」变成「安装」。**不改注册表级 PATH**（越权且难回滚），仍按手册常见问题第 8 条由用户自行添加。
- **torch/CUDA 自检（P2）**：`运行时.probe_torch` 跑 venv python 验 `torch.__version__` + `cuda.is_available()`；启动后由后台线程执行（实测 6.7 s，绝不同步阻塞首屏），结果只写日志。
- **代理自动探测（P1）**：`运行时.detect_proxy` / `effective_proxy`，按 7890 / 7891 / 10809 / 1080 顺序探测（与 `common.ps1` 的 `Get-HfProxy` 同口径），`HF_PROXY=none` 仍可强制直连；下载完成日志带「经代理 … / 直连」。
- **清单项内进度（P1）**：弹窗里该条目的「大小」列就地显示 `下载 5% · 1.02 GB / 19.53 GB`（经 `uiqueue` 回主线程，不跨线程碰控件）；镜像不返回 Content-Length 时退化为「已下 X」，每 100 MB 记一行。
- **GitHub 资产镜像回退（P1）**：`运行时.gh_download` 按「直连 → ghproxy.net → gh-proxy.com」依次尝试，`curl -C -` 续传；`common.ps1` 新增 `Invoke-GhAsset`，`01-Video2X/安装Video2X.ps1` 的压缩包下载改走它（原来只有 Invoke-WebRequest 直连）。
- `部署清单.py` 新增字段 `installer` / `install_bytes`；ffmpeg 项改为 `installer="ffmpeg"`。

### 验证
- `py_compile` 全通过；`radon mi` 两模块均为 **C**；两个 `.ps1` 解析 OK 且 **BOM 保留**。
- 运行时实测：`detect_proxy → Clash 127.0.0.1:7890`；`disk_check`（H3）需 19.53 GB / 剩 408.40 GB；`probe_torch → 2.14.0+cu130，CUDA 可用`（6.7 s）；`ffmpeg_capable(C:\AI\ffmpeg\bin\ffmpeg.exe) → True`；`install_ffmpeg` 幂等跳过（「已存在完整版 ffmpeg」）。
- UI 渲染：真实 App 开窗 1277×999，部署清单弹窗 836×769；注入进度后 H3 行显示蓝色 `下载 5% · 1.02 GB / 19.53 GB`，ffmpeg 行「已安装」，Video2X 仍为「安装」。

### 未闭环
- **模块规模超阈值**：`视频方案启动器.py` LLOC **1219**、`运行时.py` **1172**（阈值 1000；v1.2.23 起已累积超标），本版又各加约 70 / 136 行 —— 需一次专项拆分（部署卡拆 mixin、下载与自检拆独立模块）。
- GitHub 镜像回退覆盖「启动器内置安装器 + Video2X 脚本」；ffmpeg 的 PATH 注入仍未自动化（设计如此，避免越权改系统环境）。
- 20 GB 级下载整链仍未实测（本版只补了项内进度与断点逻辑）。
- **ffmpeg 首次安装链路未实测**：本机已有完整版 ffmpeg，只验到「幂等跳过」分支（`install_ffmpeg` 立即返回「已存在完整版」）；下载 → 解压 → 能力探测那条路还没真跑过 150 MB。

## v1.3.0 · 2026-10-27

**改名：程序对外名称改为「ComfyUI 启动器」，exe 产物改为 `ComfyUI启动器.exe`。**

### 用户需求
「程序需要改名为，comfyui启动器。还需要 releases一下。」

### 变更
- 窗口标题 `视频方案启动器 v1.2.29` → **`ComfyUI 启动器 v1.3.0`**；左栏品牌 `视频启动器` → `ComfyUI 启动器`；启动日志首行改为 `ComfyUI 启动器已启动`；主文件 docstring 同步。`APP_VER` 随之升到 **v1.3.0**。
- `VideoLauncher.spec`：`name='VideoLauncher'` → `name='ComfyUI启动器'`，产物变为 `dist/ComfyUI启动器.exe`（**spec 文件名保留**，构建命令不变）。
- **内部标识一律不改**：桥接扩展目录 `custom_nodes/video-launcher-bridge`、工作流同步子目录 `user/default/workflows/video-launcher`、`client_id="video-launcher"`、源码文件名 `视频方案启动器.py`。这些是已落在本机 ComfyUI 里的既有路径与协议名，跟着改会让已装的桥接扩展与同步目录变成孤儿。
- 文档同步：`launcher/README.md`（标题、产物名、清残留命令）、根 `README.md`（Releases 下载指向）、`launcher/AGENTS.md`（常用命令）、`launcher/DEVELOPMENT.md`（标题）。

### 验证
- `py_compile` 全通过；带 `TCL_LIBRARY` / `TK_LIBRARY` 打包，产物 `dist/ComfyUI启动器.exe` **13,320,248 B**（≈13.32 MB，TOC 含 `pyi_rth__tkinter`，不是 10.19 MB 的无 tkinter 坏版）。
- exe 实跑：窗口 1277×999、标题 `ComfyUI 启动器 v1.3.0`、无 `崩溃日志.log`；`PrintWindow` 截图核对左栏品牌 `ComfyUI 启动器` 完整显示、部署卡「就绪 15 / 16」正常。

## v1.2.29 · 2026-10-26

**新：把「工作流目录」纳入部署清单，缺失时可一键恢复到合规状态（第 16 项，公共组）。**

### 用户需求
「工作流目录如果不存在，也可以在部署清单里面把它做到符合标准。」

### 背景（本机实测）
`C:\AI\ComfyUI\user\default\workflows` **根本不存在** —— 也就是说内置六套方案的 workflow json 一个都加载不了，
但部署清单里没有任何一项反映这件事（清单只覆盖底座 / 节点 / 权重）。

### 变更
- `部署清单.py` 新增第 16 项 `workflows`（公共组）：
  - `check=()` **动态判定** —— 运行时以「部署仓库 `workflows/` 下实际有哪些 json」为准（`运行时.workflow_files`），
    上游加工作流不用改代码；仓库里没有 `workflows/` 时该项直接判「缺失」并说明原因。
  - `restore="workflows"` —— 声明式动作标记，UI 据此渲染「恢复」按钮。
- `运行时.restore_workflows(cfg)`：把 `{deploy_root}/workflows/**/*.json` **压平**复制到
  `{comfy_dir}/user/default/workflows/`，目录不存在自动创建，已存在的跳过（**幂等**）。
  压平是必须的：启动器 `scan_workflows` 只扫工作流目录**顶层**，而仓库是按 FlashVSR/SeedVR2/MiniMax 分子目录存的。
- `视频方案启动器`：`_deploy_action` 增加第三类动作「恢复」（优先级：安装 > 恢复 > 下载）；
  `_restore_deploy` / `_run_deploy_restore` 后台执行，完成后自动 `_refresh_deploy` + `_rescan_wf_dir`（工作流下拉立刻刷新）。

### 验证（本机端到端，最终口径）
- 以 GitHub `main` 的 git tree API 为准：`workflows/` 下 **11 个 json**；逐个比对 git blob sha ——
  本地快照 **11/11 一致**、部署目录 **11/11 一致**，内容确实是最新的。
- 初始：`workflows` 项「缺失」。
- 点「恢复」→ 铺进 `{comfy_dir}/user/default/workflows` → 复测「就绪」，实际占用 **29 KB**；
  `scan_workflows` 扫到 **11 个**，与仓库一一对应。
- 再点一次 → **0 复制 / 11 跳过**（幂等，符合 AGENTS「重跑不重下」的约定）。
- 清单整体：**就绪 15 / 16**，只剩 Video2X 未装。

### 附带修掉的一个部署漂移（这才是「数据不是最新」的真相）
部署根 `C:\AI\video-upscale-deploy\workflows` 原本只有 **3 个仓库里根本不存在的旧文件**
（`FlashVSR-12G-无音轨素材` / `FlashVSR-12G-有声素材` / `SeedVR2-12G-1080p`，来自更早的部署），
而内置方案引用的 4 个（`SeedVR2-放大1080p-标准`、`SeedVR2-放大2160p-4K极致`、
`MiniMax-H3-文生视频T2V`、`MiniMax-H3-图生视频I2V`）一个都没有。

处理：先把仓库的 11 个 json 同步进部署根，再把那 3 个非仓库文件**移出**到 `_legacy_workflows/`（不删除）；
ComfyUI 工作流目录里同名的 3 个也一并移到 `user/default/_legacy_workflows/`，避免下拉里混着来历不明的条目。
现在两边都是干净的 11 个。

## v1.2.28 · 2026-10-26

**改：下载提速 35~200 倍 —— 源换成 ModelScope + 分段并行 + sha256 校验。**

### 用户反馈
「我现在正在下载，但是速度似乎很慢」「是不是要使用多线程下载？我记得之前 Agent 帮我下载就会非常快」。

### 实测矩阵（同一文件 `vae/minimax_h3_video_vae_int8_convrot.safetensors`，2.62 GB，本地 200M 宽带）

| 方案 | 实测速度 | 备注 |
|---|---|---|
| hf-mirror 单连接 | **0.43 MB/s** | 应用里就是这个，2.6 GB 要爬 1.7 小时，且会**中途卡死**（实测 102 MB 后 10 秒零增长） |
| hf-mirror 4 连接 | 1.37 MB/s | 约 3 倍 |
| hf-mirror 8 连接 | 2.18 MB/s | 约 5 倍 |
| Clash 代理 → huggingface 单连接 | 0.57 MB/s | 代理也救不了 |
| Clash 代理 → huggingface 4 连接 | 0.76 MB/s | |
| **ModelScope 单连接** | **15.4 MB/s**（峰值 50+，随后掉到 11） | 国内 CDN，先快后限速 |
| **ModelScope 8 段并行** | **98.4 MB/s**（2.62 GB / 27 s，sha256 通过） | 当前方案 |

结论：**换源比加线程重要得多**（35 倍 vs 5 倍），但单连接会被 CDN 限速，所以两个一起上。

### 变更
- **源优先级**（`运行时.hf_sources`）：`ModelScope → hf-mirror`。ModelScope 的 `Comfy-Org/MiniMax-H3` 与 HF **逐文件字节数、sha256 完全一致**（已核对 5 个文件），可直接互换。
  `HF_SOURCE=ms|hf` 可强制指定，`MS_ENDPOINT`/`HF_ENDPOINT` 可换端点。
- **分段并行**（`运行时._parallel_download`）：把 `[已有字节, total)` 切成 N 段（`HF_CONNECTIONS`，默认 8），每段一个 curl `-r` 写 `<dest>.parts/partNN`，全部到齐后顺序追加。
  - 续传粒度 = **每个 part 自己的大小**；curl 自带的 `-C -` 偏移是相对整文件的，跟 `-r` 分段冲突，所以不用它。
  - **单连接爬到一半的文件也能转成分段收尾**（`base = 当前文件大小`，只对剩余区间切段）。
  - 服务器忽略 Range（每段拿到整份）→ 段大小校验不过 → 明确报错，不静默产出坏文件。
- **sha256 校验**（P2 项落地）：`部署清单` 的 5 个 H3 权重补 `sha256` 字段（取 ModelScope API 原值，与 HF `lfs.checksum` 逐字一致）；`hf_pull(..., sha256=)` 下完即校验，
  - 不匹配 → 文件改名 `.bad` 并报错（避免坏残件被下次"续传"当成正常前缀）；
  - 已存在且大小达标时也校验（老版本留下的坏件会被识别并隔离）。
- 进度日志加**瞬时速度**：`[部署] H3 双 VAE 下载中 42%（1.1 GB / 2.62 GB，48.3 MB/s）`。

### 验证
- 干净下载 2.62 GB：**27.2 s / 98.4 MB/s**，`sha256 = 52a2c8c7…c60c0e` 与镜像一致 → PASS。
- 续传路径：从 2.52 GB 残件续到 2.62 GB，3.7 s / 73.9 MB/s，段大小与合并结果均校验通过。
- ⚠️ 一次失败案例记录：验证时我用 `taskkill /IM python.exe` 杀进程，**curl 子进程存活**并继续写同一文件，与并行下载的追加写撞车 → sha256 失败。
  这属于操作失误（不是代码缺陷），但正是它促成了 sha256 校验 + `.bad` 隔离的落地。
- exe **11,248,471 B**，含 `pyi_rth__tkinter.py`（不是「假发版」）。

## v1.2.27 · 2026-10-26

**修：大小列一半是「-」—— 目录型条目永远算不出体积（用户反馈：有的有大小、有的没有，不正常）。**

### 根因
`大小` 列只读 `部署清单.expect`（期望字节数），而 `expect` 只有 4 个权重项写了；目录型条目
（`custom_nodes/*`、`models/FlashVSR-v1.1`、`comfy_dir` 底座、ffmpeg）全是 `None` → 一律显示 `-`。
也就是说：**装得再满，也从来没有"实际占用"这个概念**，只有"该多大"。

### 变更
- `运行时.path_size(p)`：文件 → 自身字节数；目录 → `os.scandir` 递归合计。实测 ComfyUI-Manager
  （14.8 MB / 上千文件）36 ms、FlashVSR-v1.1（6.47 GB）<1 ms，15 项全量探测 **< 100 ms**，主线程直接算不卡。
- `deploy_inventory` 多返回一项 **实际大小**（6 元组 → 7 元组：`key/名称/状态/说明/期望/实际/脚本`），
  顺带把"是否达标"的判断也改成用 `path_size`（目录也能校验大小）。
- 显示口径（`_size_text`）：**就绪/不完整 → 磁盘实际占用**；**缺失 → 还需要多大**；
  未装且体积随 release 变（Video2X）→ 用条目新增的 `size_hint`（`约 190 MB`，GitHub 6.4.0 的 zip 实测 187.9 MB）。
- 侧栏 `_deploy_brief` 补「不完整」场景：`不完整 · 已有 577 MB / 需 3.18 GB`。

### 验证
- `verify_deploy.py`：15 项字段齐全（含新增 `group`）、7 元组、`comfy_base` 实际大小 > 0、未安装项 = 0 —— **全部通过**。
- 本机实跑数值：ComfyUI 底座 25 KB、ComfyUI Python 256 KB、Manager 15 MB、VHS 537 KB、ffmpeg 213 MB、
  FlashVSR 节点 6 MB、FlashVSR 权重 **6.47 GB**、SeedVR2 节点 10 MB、3B FP8 **3.16 GB**、VAE 478 MB、Video2X `约 190 MB`。
- 构建：exe **11,239,674 B**，含 `pyi_rth__tkinter.py`。

### 说明
- `ComfyUI 底座`/`ComfyUI Python` 显示的是被检查文件（`main.py` / `python.exe`）本身的大小，不是整个 ComfyUI 目录
  （那会把几十 GB 模型也算进来，反而误导）。要改成"整个安装目录"只需给条目加一个 `size_of` 字段。

## v1.2.26 · 2026-10-26

**改：部署清单按「工作流」分组、做成卡片式（用户反馈：这个工具挂着几条工作流，每组要部署的东西不一样，得分开看）。**

### 用户原话
「现在的下载模型的很多素材，我觉得应该做一下区分……每个工作流有它自己需要部署的内容。所以对于需要部署的内容的分类，就按照公共类、不同功能它需要的部署分类……最好是能做成卡片式的。」

### 变更
- **数据层加 `group`**（`部署清单.py`）：新增 `GROUPS`（5 组：公共组件 / Video2X / FlashVSR / SeedVR2 / MiniMax H3，各带一句话说明），15 项逐项标 `group`；新增 `group_of(key)` / `items_of(group)`。分组是**单一数据源**，UI 不再自己写死分类。
- **弹窗改成卡片**：每张卡 = 状态点 + 组名 + 右侧「全部就绪 5/5 / 缺 N 项 0/1」+ 一句说明 + 组内逐项行（名称 / 状态 / 大小 / 操作）。卡片纵向排布在可滚动画布内，窗口 820×680、可缩放。
- **组的判定口径**：`node_vhs`（VideoHelperSuite）归**公共**——它是通用视频读写节点，三条 ComfyUI 方案都要用，只是安装脚本恰好挂在 FlashVSR 的 `.ps1` 里；`ffmpeg` 同属公共。
- 侧栏摘要维持一行（`就绪 12 / 15` + 待处理清单），不重复展示分组，避免侧栏过载。

### 验证
- `probe_deploy.py`：`POPUP_CARDS=5`，逐卡输出 `公共组件 全部就绪·5/5`、`Video2X 缺 1 项·0/1`、`FlashVSR 全部就绪·2/2`、`SeedVR2 全部就绪·3/3`、`MiniMax H3 缺 2 项·2/4`；`POPUP_CELLS=60`（15 行 × 4）；`POPUP_ACTIONS={'已安装': 12, '安装': 1, '下载': 2}`。
- 构建：exe **11,241,090 B**，含 `pyi_rth__tkinter.py`。

## v1.2.25 · 2026-10-26

**改：部署卡按用户反馈重做 —— 就绪项显示「已安装」不再给按钮、缺失项必须能点、明细进弹窗、无 .ps1 的权重项改走 HF 镜像下载（P1 hf_pull 落地）。**

### 用户原话反馈（两条）
1. 「有些东西没有也不能安装，ui 界面显示的不好」—— 5 个无安装脚本的项（ffmpeg、H3 四项）只显示一个点不动的灰按钮。
2. 「不缺的内容，就应该不显示安装按钮，应该显示的是已安装」。

### 根因
- v1.2.24 的行渲染对**所有**项都建「安装 / —」按钮，与状态无关：就绪项也挂「安装」，未就绪但无脚本的项只能挂个死灰按钮，语义全错。
- 侧栏固定 174px 宽 / 892px 高：名称 + 状态 + 大小 + 按钮一行放不下；把 15 项硬塞进侧栏后，卡片底边被窗口裁掉（实测 CARD_BOTTOM 顶到 960）。

### 变更
- **状态 → 动作**（`_deploy_action`）：就绪 → 绿色静态「已安装」；缺失/不完整且有 `script` → 「安装」；有 `hf` 仓库 → 「下载」；两者皆无 → 灰字「需手动」。
- **侧栏只留一行**：`就绪 12 / 15` + 「待处理：Video2X、H3 双 VAE、H3 turbo LoRA」+ 「查看并处理」按钮。实测卡底 777 < 侧栏 892，不再被裁。
- **新增「部署清单」弹窗**（`_open_deploy_window` / `_render_deploy_window`）：`grid` 四列（名称 / 状态 / 大小 / 操作）保证对齐，15 项全览；超长缺失明细截断成 `…`（无空格长 token 在 Tk 里无法折行，只能截断，全文进日志）。
- **P1 `hf_pull` 落地**（`运行时.hf_pull`）：`curl.exe -L -C - --retry 8 --retry-delay 5`，走 `hf-mirror.com/{repo}/resolve/main/{path}`，支持断点续传、`HF_PROXY` 代理、逐 10% 进度日志；退出码 0 但大小不足时明确报「大小不足（再点一次会断点续传）」而不是当成功。
- **`部署清单.py`**：H3 四项补 `hf="Comfy-Org/MiniMax-H3"` + 实测 `expect`（`20970379616` / `15687142551` / `2811065184+605254808` / `1956193000`）；新增 `by_key` / `expects_of` / `hf_paths_of`（`models/` 前缀自动去掉即仓库内路径）。
- **`运行时.deploy_inventory`**：`expect` 支持「整数 / 与 check 等长的元组」，返回项用总字节数给 UI 显示。

### 验证
- `py_compile` 三文件 OK；本机 PyInstaller 6.22.3 + `TCL_LIBRARY`/`TK_LIBRARY` 构建：exe **11,237,157 B**，含 `pyi_rth__tkinter.py`。
- `probe_deploy.py`（本地工具）：`SIDEBAR_SUM='就绪 12 / 15'`、`SIDEBAR_TODO='待处理：Video2X、H3 双 VAE、H3 turbo LoRA'`、`CARD_BOTTOM=777`、`POPUP_CELLS=64 / POPUP_DATA_ROWS=15`、`POPUP_ACTIONS={'已安装': 12, '安装': 1, '下载': 2}`。
- `hf_pull` 实测：小文件（512,120 B）下载成功；重复调用命中「已存在且大小达标，跳过」；期望值故意给大时正确报「大小不足」。

### 未闭环
- 弹窗里 `已安装` 是纯文本无交互（点不动是设计如此）；ffmpeg 仍无下载源（P2），显示「需手动」——**2026-10-27 复核：仍未做，已列入 `docs/交接-缺失下载部署.md` §9 第 5 项**。
- 下载 20 GB 级别的项未做整链路实测（只验了小文件通路）——**2026-10-27 复核：仍未做，见 §9 第 7 项**。

## v1.2.24 · 2026-10-26

**修：部署卡「安装」按钮整块不可见（P0 的一键安装等于点不到）+ 滚动条被挤没 + 版本常量漏更。**

### 根因（本机实跑 + 几何实测）
- `_build_deploy_card` 里 `cv.create_window(...)` 用的是内层自然宽：实测画布可视宽 **138px**、内层自然宽 **187px**，行右端「安装」按钮落在 **x=137** 之后，被画布整块裁掉 —— 界面上只剩圆点和名称，按钮从头到尾没出现过。
- 行内**标签先 pack、按钮后 pack**，违反 AGENTS「一行里固定元素先 pack」的既有约定：标签 `fill=x expand=True` 先吃满，按钮被挤到画布外。
- 滚动条在画布 `expand=True` 之后才 pack，被挤出卡片（截图里根本看不到滚动条），15 项 / 648px 内容只能靠滚轮盲滚。
- v1.2.23 只改了文档基线与 CHANGELOG，**漏改 `APP_VER`**，窗口标题仍显示 v1.2.22。

### 变更
- `视频方案启动器.py` 新增 `_fit_deploy_width()`：把内层窗口宽度钉到画布可视宽，并按 `画布宽 − 圆点 − 按钮 − 间距` 重算每行 `wraplength`；`<Configure>` 与每次刷新后各调一次。
- 行内改为**按钮先 pack（side=right）、标签后 pack**；长名称折行，不再横向溢出。
- 滚动条改为**先 pack**、画布后 pack。
- 行文本改成「名称 ⏎ 短状态」：`缺失` / `不完整` + `· 需 X.XX GB`（新增模块级 `_human_size` / `_deploy_brief`）；完整 note（缺哪个文件、根目录在哪）不再塞进行内。
- `_refresh_deploy(verbose=False)`：启动只打一行「探测 15 项：就绪 N / 未就绪 M」；点「刷新」或安装完成后才把每项缺失明细打进日志。
- `APP_VER` v1.2.23 → **v1.2.24**。

### 验证
- 本机 Python 3.13.15 + PyInstaller 6.22.3，带 `TCL_LIBRARY`/`TK_LIBRARY` 构建：exe **11,230,370 B**，日志含 `hook-_tkinter.py` / `pyi_rth__tkinter.py`，包内 `_tcl_data` 832 文件 / `_tk_data` 89 文件。
- 实跑：窗口标题 `视频方案启动器 v1.2.24`，主窗口正常开出。
- `probe_deploy.py`（本地工具，未入仓）逐行断言：**BTN_OUT_OF_VIEW=0**（15 行按钮全部落在可视宽内）、`SCROLLBAR=1 width=17`、内层宽 122 ≤ 画布 121+1。

### 未闭环
- 侧栏仅 174px：名称列只有 ~55px，`VideoHelperSuite` 这类长英文名会折两行且从词中断开 —— 可读性欠佳，需要一次版式决定（加宽侧栏 / 部署卡挪中栏 / 名称改短别名）。**v1.2.26 已解决**：15 项明细移入分组卡片弹窗，侧栏只留一行摘要 + 「查看并处理」按钮，不再受 174px 约束。

## v1.2.23 · 2026-10-26

**新：缺失部署清单卡（P0 步骤 1–6）—— 部署完整性一键探测 + 一键安装。**

### 根因（调研 docs/交接-缺失下载部署.md + 交叉验证）
- 启动器此前没有"部署清单"概念：15 项模型 / 工作流资产（SeedVR2 3B fp8、FlashVSR-v1.1、Video2X 等）是否就绪、缺哪几项、怎么补，全靠人工翻目录或跑 `.ps1` 试错。
- `docs/交接-缺失下载部署.md` 明确列为待办：本机与部署仓库对不齐时（镜像回退、单文件补下）缺少可视化的"差哪了"。

### 变更
- 新增 `launcher/部署清单.py`：纯数据模块 `DEPLOY_ITEMS`（15 项，字段 key/name/root/check/expect/script/desc），尺寸经 `hf-mirror.com` API 复核（seedvr2_ema_3b_fp8_e4m3fn = 3.16 GB、ema_vae_fp16 = 0.47 GB、FlashVSR-v1.1 全仓 6.47 GB）；`has_installer(key)` 判断有无安装脚本。
- `launcher/运行时.py`：新增 `deploy_inventory(cfg)`（返回 6 元组 key / 名称 / 状态 / 说明 / 期望大小 / 脚本，状态 ∈ 就绪 / 缺失 / 不完整）+ `_resolve_deploy_root(cfg, root)`（配置键名或绝对路径归一）。
- `launcher/视频方案启动器.py`：侧栏新增「部署清单」卡（`_build_deploy_card` + 刷新按钮 + 滚动清单行）、`_refresh_deploy`（主线程重跑探测重建行）、`_install_deploy`（互斥 + 校验脚本存在）、`_run_deploy_install`（后台线程 subprocess 跑安装 `.ps1`，stdout 逐行 `strip_ansi` 进日志，完成 `root.after(0, _refresh_deploy)` 回调刷新；`node_` 开头提示重启 ComfyUI）。

### 验证
- `py_compile` 三文件 OK；`verify_deploy.py` 断言 15 项字段完整 + `deploy_inventory` 就绪 / 缺失 / 不完整判定全部 PASS。
- UI 渲染 / 落点 / 亮度需本机实跑（沙箱无法跑 tkinter）；P1（hf_pull 单文件补下 + 镜像回退 + 进度 UI）、P2（下载速度 / SHA256 / torch 探测 / ffmpeg 一键装 / 磁盘预检）待实现。

## v1.2.22 · 2026-10-26

**修：右栏详情卡第三个按钮「加载到画布」被切掉、左栏长路径从单词中间断开 —— 三处"看起来像被裁"的排版缺陷。**

### 根因（用户截图 + 实测量化）
1. **详情盒写死 `WF_DETAIL_H = S(336)`** 且 `pack_propagate(False)`：内容装不下就静默截断。
   实测「SeedVR2 · 极致 2160」内容需要 **367px**，超 31px → 第三行按钮被切到只剩一条上边框；
   「MiniMax H3 · 图生视频 I2V」在 v1.2.20 的 wraplength 下描述占两行，同样超了 2px
   —— 用户截图里两个按钮下面那条细线，就是被切掉的「加载到画布」的上边框。
2. **左栏设置值行 `wraplength=S(168)` 比实际可用宽窄 30~40px**：Tk 只按空格断词，
   一长串路径没有空格，就从中途硬断 —— `C:\AI\ComfyUI\.venv\Scripts\python.exe`
   被切成 `…\Scripts\py` + `thon.exe`，看起来像"被裁掉一截"。
3. **右栏描述 `wraplength=S(250)` 同样偏窄**（内层可用约 312px）：261px 的一句描述
   被提前折行，末尾「。」孤零零占一行。

### 变更
- `ui_kit.py` 新增 `wrap_at_separators()`：设置值行按 `\` `/` `_` 分隔符折行
  （用 `tkinter.font.Font.measure` 量像素，只在分隔符后断），`wraplength` 放到可用宽。
- 详情盒高度改为**按内容长、只增不减**：`show()` 末尾实测 `inner.winfo_reqheight()+2`，
  超过当前盒高就长高。只增不减是为了切回矮方案时不收缩、上排高度不来回跳
  （这正是当初写死 `WF_DETAIL_H` 的原因，`WF_DETAIL_H` 降级为起始值）。
- 描述 `wraplength` S(250) → S(300)；`目标 ComfyUI :8188` 去掉多余空格 → `ComfyUI:8188`。

### 验证（逐方案量化）
| 方案 | 内容需要 | 盒高 | 状态 |
|---|---|---|---|
| FlashVSR 通用/动画 4x | 336 | 338 | 完整 ✓ |
| SeedVR2 · 标准 1080p | 336 | 338 | 完整 ✓ |
| **SeedVR2 · 极致 2160** | **387** | **389** | **完整 ✓（修复前 367>336 被裁 31px）** |
| MiniMax H3 · T2V / I2V | 336 | 338 | 完整 ✓ |

左栏五组路径折行断点全部落在分隔符之后；详情描述单行、句号同行；渲染截图亮度 45.0（深色 40~55）。

## v1.2.21 · 2026-10-26

**修：MiniMax H3 图生视频「首帧不生效」—— 提示词不符合官方 I2VA 结构。**

### 根因（查证自 MiniMax 官方仓库 + ComfyUI 源码 + 本机 ComfyUI `/history`）
1. `workflows/MiniMax/MiniMax-H3-图生视频I2V.json` 的 prompt 与 T2V 那份**逐字节相同**
   （1647 字符，全篇"雨后都市天台追逃"），既没有官方要求的首行对齐句，也没有三个核心字段。
   MiniMax 官方指南 `skills/h3-prompt-writing/references/base-en.txt` §2.1 写明
   「**I2VA always uses**：`For the target video, at 0.00 seconds into the target video,
   <Picture 1> (from [Shot 1]) is fully referenced.`」，且必须是第一行、后空一行，
   再接 `integrated_multimodal_description` / `overall_soundscape` / `non_diegetic_music`。
2. 启动器没有提示词入口（H3 卡只有一段"去网页调"的说明），只能吃 JSON 里的死提示词。
3. 旁证：修复前 15:14 那次提交到 ComfyUI 的图是 **23 节点、无 LoadImage、`first_frame=None`**
   —— 实际执行的根本是 T2V，用户看到的"图生视频"从来就不是图生视频。

### 变更
- 新增 `提示词.py`（`build_i2v_prompt()` / `apply_prompt()` / `MM_PROMPT_DEFAULT`，
  由 `运行时.py` 转出、主程序接口不变）：按官方结构自动补对齐句与缺失字段；
  已手写对齐句的不重复加、不覆盖正文（幂等）。单列一个模块是因为这套写法是**官方规范**
  而非实现细节，改动要一眼可见；顺带把 `运行时.py` 拉回 1000 行拆分阈值以内。
  文生视频图**不加**对齐句（那是 I2VA 专用指令），且只在你改过默认值时才覆盖。
- 启动器 MiniMax 卡加提示词输入框（切引擎不丢内容）+「恢复默认提示词」。
- 输入选择器放开 `png/jpg/webp/bmp`：图生视频可直接给图片，不再只能给视频抽首帧。
- `桥接资源.py`：`mm_i2v` 改指专用画布原件 `MiniMax-H3-图生视频I2V.json`
  （LoadImage 已接进 `first_frame`，画布上能直接换图）；原件缺失时仍回落
  T2V 通用画布 + `build_i2v_ui()` 运行期补节点。
- 两份 MiniMax API 图的 `width/height` 接回 `115 ResolutionSelector`
  —— 此前 115 是**孤儿节点**，画布上改比例对推送无效。
- I2V API 图的内置提示词换成官方结构的默认文案（不装启动器、直接推 JSON 也是对的）。

### 验证
- 同一张首帧（1088×608 山谷）+ 新提示词实跑：输出**首帧与输入构图一致**，尾帧仍在同一场景
  （云在动、镜头微推），不再跑飞。864×480 / 124 帧 / 5.17s / 带音轨，**135 秒**（turbo 8 步）。
- 对照：修复前 250 秒（20 步、无 turbo）出的是完全无关的都市天台。

### 注意
- 提示词用**英文**写（官方：正文用英文，对白 / 画面文字保留原文）。
- 首帧会被节点**硬拉伸**到画布尺寸（源码 `_resize(first_frame[:1], w, h, "disabled")`，
  `last_frame` 反而是保持比例裁切），素材比例要跟画布比例对齐，否则会拉扁。

## v1.2.20 · 2026-10-14

**修：工作流的成品会落到 ComfyUI 自带的 `output\`，而不是界面显示的「输出目录」。**

### 根因（查证自 ComfyUI 源码 + 本机磁盘实证）
工作流里 `SaveVideo` / `VHS_VideoCombine` 的 `filename_prefix` 是**相对路径**
（`video/seedvr2`、`upscaled/flashvsr`），落点基准是 **ComfyUI 进程的输出根**；
而输出根由启动参数决定 —— ComfyUI 只在 `if args.output_directory:` 为真时才切换
（`comfy/cli_args.py:72` 定义、`main.py:159` 生效），不传就用 `folder_paths.py:69`
的默认 `<comfy_dir>\output`。本程序拉起 ComfyUI 时**漏传了这个参数**，
于是成品跑到了 `C:\AI\ComfyUI\output`（实测 19 个文件），
而界面一直显示 `E:\VideoUpscale\output`（实测 0 个文件）。

> 批量放大那条路没暴露该问题：`02-FlashVSR/批量放大.ps1` 跑完会按差集把产物
> `Move-Item` 到 `$OUTPUT_DIR`，所以"看起来是对的"。只有画布手动跑没有搬运环节。

### 变更
- `服务面板.py` 启动 ComfyUI 的命令补上 `--output-directory CONFIG["output_dir"]`：
  传参前 `os.makedirs(exist_ok=True)`（ComfyUI 只会用不会建）；目录建不出来时**降级为不传**
  并记一条 `warn`，不让服务起不来。
- `APP_VER` → v1.2.20。

### 注意
- **必须重启 ComfyUI 服务才生效** —— 程序检测到服务已在运行就不会重启它。
- 之前落在 `C:\AI\ComfyUI\output` 的历史文件不会自己搬家；ComfyUI 前端「历史」里的
  旧任务预览可能因输出根已改而找不到（文件本身还在磁盘上）。
- 配套的部署脚本侧改动见根仓库 CHANGELOG 的 v1.9.1。

## v1.2.19 · 2026-10-14

**本仓库并入部署仓库 `video-upscale-deploy` 的 `launcher/` 子目录，并让 `deploy_root` 自动定位。**

`video-launcher` 与 `video-upscale-deploy` 本来就是同一个产品的两面 —— 本程序直接调部署包里的
`02-FlashVSR/批量放大.ps1`、`03-SeedVR2/批量放大.ps1`。拆成两个仓库后，每次改路径都要两边同步
（v1.2.18 那次工作流改名就同步了三处）。本版起合并进部署仓库，`launcher/` 为新家；
合并用的 `git subtree`，**本文件所在旧仓库归档只读，历史上限至 v1.2.18**。

### 新增
- **`deploy_root` 自动定位**（`视频方案启动器.py` 的 `_autodetect_deploy_root`）：
  程序若在 `<某目录>/launcher/` 下、且上一级含 `02-FlashVSR` 或 `03-SeedVR2`，就把上一级当部署根。
  判据与 `运行时.STARTUP_PROBES` 里 deploy_root 那一项保持一致 —— 光有目录不算数，要有引擎子目录，
  免得把「目录在、脚本没铺」的半成品当成有效部署。

### 优先级（从高到低）
1. `启动器配置.json` 里显式写的 `deploy_root`
2. 自动定位结果
3. 内置兜底值 `C:\AI\video-upscale-deploy`

自动定位**只在兜底值不成立时**才启用（换机器、换盘、整包挪走），所以本机
（`C:\AI\video-upscale-deploy` 真实存在）行为完全不变。

### 变更
- `APP_VER` → v1.2.19。
- `README.md`：首部加「它现在住在哪」；「覆盖默认路径」补上三级优先级；
  「相关仓库」改名「所属仓库」；打包一节补上 tkinter 打包坑的警告（完整成因见 `AGENTS.md`）。

## v1.2.18 · 2026-10-14

**同步部署仓库 v1.8.0 的工作流改名：6 条路径引用 + 画布原件映射全部更新。**

部署仓库 `video-upscale-deploy` 把工作流统一改名成 **`<引擎>-<效果>-<档位>.json`**
（原来 `FlashVSR-12G-*` / `seedvr2_upscale_*` / `FlashVSR放大工作流-*` 三套命名混用，
看名字读不出用哪个模型、什么效果），并撤销 `API导出/` 子目录。本版只跟随改名，**不改行为**。

### 变更
- **`运行时.py` 的 `WORKFLOWS` 六条路径**全部换新名：
  `FlashVSR/FlashVSR-放大2x-有声素材.json`、`FlashVSR/FlashVSR-放大2x-无音轨素材.json`、
  `SeedVR2/SeedVR2-放大1080p-标准.json`、`SeedVR2/SeedVR2-放大2160p-4K极致.json`、
  `MiniMax/MiniMax-H3-文生视频T2V.json`、`MiniMax/MiniMax-H3-图生视频I2V.json`。
- **`桥接资源.WF_UI_SOURCES`（「加载到画布」用的画布原件名）**同步换新名——
  ComfyUI 的 `user/default/workflows/` 下 11 份 UI 原件已改成同名同档：
  `FlashVSR-放大2x-提速.json`、`FlashVSR-放大4x-画质优先.json`、
  `SeedVR2-放大1080p-标准.json`、`MiniMax-H3-文生视频T2V.json`。
- **`运行时.cleanup_synced_api` 的 `ours` 集合改成新旧名并集**：v1.2.16 误同步用的是旧名，
  从任一旧版本升上来都要能清干净，不能只留新名。
- `桥接资源.py` 两个版本注释（模块头 + `BRIDGE_INIT` 生成物）→ v1.2.18。

### 注意
- 部署仓库 `workflows/` 里的文件是**运行时从 `deploy_root` 现读的**，所以升级完要确保
  那边的仓库已拉到 v1.8.0；否则推送会报"找不到图"。
- 画布原件的文件名变了，`启动器配置.json` 里的 `wf_alias` 键（旧文件名）会全部失配 ——
  本机那份已按新名重写；别名现在只补文件名装不下的细节（批大小 / 显存开关 / 分辨率上限）。

## v1.2.17 · 2026-10-12

**「加载到画布」一键直达：经桥接扩展把工作流载入 ComfyUI 画布（只加载、不执行）。**

用户实测反馈 v1.2.16"没成功"。逐项查证本机安装（前端 `comfyui_frontend_package` 1.53.6 +
server.py）后定案根因：**同步过去的 6 份全是 API 格式，而 ComfyUI 画布只认 UI 格式**；
且官方**没有**任何"远程载入画布"的接口（`/prompt` 是执行；`?workflow=` URL 参数是未实现的
feature request #9858；前端源码里的 "API Format" 全是导出功能）。社区成熟做法（如
Comfy-Cozy 的 push_workflow_to_canvas）是装一个极小的桥接扩展，遂采用。

### 新增
- **桥接扩展 `video-launcher-bridge`**（源码常量在 `桥接资源.py`，约 60 行、零依赖）：
  后端挂 `GET /video_launcher/ping`（存活探测）与 `GET /video_launcher/pending`
  （取走待加载请求，取走即删）两个只读路由；前端 `web/js/bridge.js` 每 0.8s 轮询，
  收到请求即 `app.loadGraphData()`。不注册节点、不执行任何图逻辑。
- **`运行时.install_bridge(cfg)`**：把扩展写进 `comfy_dir/custom_nodes/`（幂等，内容一致
  就不动）；启动 `__init__` 自动调用，装/更新时日志提示"重启 ComfyUI 一次生效"。
- **`运行时.load_to_comfy(cfg, name, wf_id, data)`**：写 `pending.json`（原子替换）+
  拉起浏览器；只加载不执行。
- **`WF_UI_SOURCES` 映射**（宁缺毋滥）：五套内置方案绑 ComfyUI 里的 UI 原件；
  `sv_max`（2160 是补绑参数、无 UI 原件）显式为 None，按钮给诚实提示而不是猜图。
- **`build_i2v_ui`**：MiniMax T2V 画布是 T2V/I2V 通用（`first_frame` 没接线 = 文生视频），
  I2V 加载时临时构造——深拷贝画布、加一个 LoadImage 接进子图实例的 `first_frame`，
  原件不动。
- **ui_kit.WorkflowDetail**：动作按钮改**两行网格**（推送/入队 一行，加载到画布+备注 一行；
  AGENTS.md 规矩：平分宽不够就换行排布），新增 `on_load` 回调。
- **`运行时.cleanup_synced_api(cfg)`**：清掉 v1.2.16 误同步的 API 格式文件
  （只动我们自己建的 `video-launcher/` 子目录，混入外来文件则整目录保留）。
- 新数据模块 `桥接资源.py`（运行时.py 逻辑行 974→931；>1000 必拆）。

### 移除
- `运行时.sync_workflows_to_comfy`（v1.2.16 的 API 格式同步，画布打不开）及其启动调用。

### 设计要点
- `bridge_ready` 必须**核对 ping 应答内容**：`http_json` 任何失败（含 404）都返回 None，
  只看"没抛异常"会把 ComfyUI 的 404 当成桥已生效。
- 扫描/加载进来的本地图直接用原件（须 UI 格式，API 格式明确提示"画布打不开，要执行请推送"）。
- 桥未生效时（扩展装好但 ComfyUI 未重启）按钮给明确指引，不发请求。

### 验证
行为 238/238（v1.2.16 段改写为 v1.2.17 等价断言：安装幂等 / 内容一致 / 404 不算通 /
I2V 构造与原件不动 / 映射缺省 / 清理保外）；渲染（shot_ui）四按钮两行 `[2,2]` 全等不裁字、
工作流卡完整；exe 13,342,967 字节，verify_exe 按精确标题 `视频方案启动器 v1.2.17` 命中、
watch_flash 全程 0 控制台窗口。

## v1.2.16 · 2026-10-11

**启动即把内置方案同步进 ComfyUI 工作流目录（相当于"仅加载"）。**

用户反馈：想要的是"相当于 ComfyUI 加载指定工作流"——在 ComfyUI 里打开工作流、自己设首帧图/参数再 Queue，
而不是被强制走启动器的推送链路（I2V 因此必须先在启动器里选素材）。对比两种做法后，
"启动自动同步"比加"仅加载"按钮更简单也更省事（纯后端、不动固定高度卡片），于是做成前者。

### 新增
- **`运行时.sync_workflows_to_comfy(cfg)`**：启动时把六套内置方案的 API 图拷贝到 ComfyUI 的
  `user/default/workflows/video-launcher/` 子目录（可被 `comfy_workflows_dir` 覆盖）。
  用户在 ComfyUI 网页里 工作流 → 打开（API 格式）→ video-launcher/… 即可加载到画布，
  自行设置首帧图/参数后点 Queue。一次到位覆盖全部内置方案，不用逐个点按钮。
- 主文件 `__init__` 在扫描工作流目录之后调用它，启动日志给出同步份数与目标路径。

### 设计要点
- 落在 `video-launcher/` **子目录**（命名空间隔离），不污染 ComfyUI 原有的工作流文件。
- 去重：FLASHVSR 两个方案共用同一份 api 字典，只写一份；最终 6 份（含 MiniMax 两套、SeedVR2 两套）。
- 只做文件拷贝，不校验、不转换、不要求 ComfyUI 在运行；目录不存在 / 单份写失败都给可读说明、
  不抛异常、不阻断其余。
- 内置方案是 API 格式，ComfyUI 里用「打开（API 格式）」加载（普通「打开」认 UI 格式）。

### 验证
行为 229/229（新增 6 条 v1.2.16 守卫：去重 / 合法图 / 子目录隔离 / 目录缺失不崩 / 启动调用）；
pylint 无 E；radon 无 D；vulture 净；exe 13,337,586 字节 + verify_exe（标题 v1.2.16 渲染正常）
+ 闪窗 0；主文件逻辑行 902（余量 98）。

## v1.2.15 · 2026-10-10

**六套内置方案全部可直推：MiniMax 子图展开成 API 图 + I2V 首帧自动抽取 + SeedVR2 补绑。**
来自用户反馈："「MiniMax H3 · 图生视频 I2V」该方案没有内置 API 图……应该每个下拉菜单都可以推"。

### 新增

- **MiniMax 两套内置方案绑上真实 API 图**：画布里那份 `MiniMax-H3-T2V-12G-864x480.json`
  是子图（21 个内部节点 + 切换开关），转换器暂不支持子图 —— 离线把子图**展开**成普通图，
  按**实例 widgets_values**（864×480、时长 5s、种子等）校正后转成 API 格式，存
  `workflows/MiniMax/MiniMax-H3-T2V.json`（23 节点）与 `MiniMax-H3-I2V.json`（24 节点）。
- **I2V 首帧自动抽取**（`运行时.extract_first_frame` + `apply_input_image`）：I2V 图里的
  `LoadImage` 吃的是 ComfyUI input 目录文件名，而启动器的输入是视频 —— 推送时自动用 ffmpeg
  抽所选视频的**第一帧**存成 `input/launcher_first_frame.png` 喂进去。图里没有 LoadImage
  时原样返回；素材没选/不存在给可读提醒。
- **SeedVR2 两套内置方案补绑**（同一类欠账）：`sv_std` 绑现成的
  `SeedVR2-12G-1080p.json`；`sv_max` 由它派生 `SeedVR2-极致-2160.json`（resolution 2160），
  方案名与描述从「极致 原画」改为「极致 2160」—— SeedVR2 节点**没有「保持原画」参数**
  （短边必须给目标值），原描述是做不到的承诺。
- 顺手给转换器补了一条 V3 动态输入规则（`values.a` 这类**定义里没有但 UI 里有连线**的输入
  也照写进 API —— ComfyMathExpression 等动态节点依赖它）；SaveVideo 的 V3 动态 combo
  （format/codec）在离线展开时按实例值显式补回。

### 设计要点

- **子图实例的 `widgets_values` 才是权威值**：内层节点的同名副本是陈旧快照（实测 131 号
  节点内层存着 1344×768 / value_1=2 / value_2=6，实例里是 864×480 / 5 / 8）—— 展开时一律
  以实例为准注入。子图边界链接：输入 `origin_id=-10`（origin_slot = 输入序号）、
  输出 `target_id=-20`。
- 抽首帧的 ffmpeg 是第 9 个子进程调用点，照例带 `NO_WINDOW`（守卫计数 8→9）。

### 真机 400 回归（推送实测后补的两个修复）

用户真推了一次，服务端回了两条错 —— 说明"改完不实测"就是不行：

- `ComfyMathExpression` **缺必填输入 a**：V3 动态槽（Autogrow）下发要用**带点全名**
  `values.a`；我第一版按服务端报错的 `details: a` 去扁平化成 `a`，**仍然被拒**
  （details 是模板名，具误导性）。A/B 实测：`a` 报错、`values.a` 过。
- `LoadImage` **图名无效**：I2V 没选素材时我**只记日志照样推**（图里留着不存在的
  占位名），必然 400 —— 改成拿不出首帧就**中止推送**并说明原因。
- 实测方法（两条都是教训，已落到 `_audit/probe_*.py`）：
  ① 探针图里**输出没人消费的节点不会被强制校验**（第一轮探针因此给出假绿灯，
     必须拿真图做 A/B）；② "毒节点"也必须接输出节点才被校验，且 ComfyUI 是按
     **单个 output** 校验的——某条输出无效只是被忽略（`Output will be ignored`），
     其余输出照常排队执行，所以毒节点拦不住执行。
  最终结论：修正后的 T2V / I2V 两图，服务端对 output 92（SaveVideo）**校验通过**。
- 另修：抽首帧的 ffmpeg 输出接 PIPE 不读会把管道写满、卡死进程（改落文件）。

### 验证

行为 223/220（+4 条新守卫，含动态键与"给不出图就中止"）；pylint 无 E；radon 无 D；
vulture 净；渲染全绿；exe 13,335,766 字节 + verify_exe + 闪窗 0；
主文件逻辑行 902（余量 98）。

## v1.2.14 · 2026-10-10

**ComfyUI 里存的工作流全量并入 + UI→API 转换器 + 工作流备注名。** 来自用户反馈："comfyui
本身有很多工作流，帮我筛选一下，找到现在没有的并入使用；工作流选择之后可以增加备注名"。

### 新增

- **启动自动扫描 ComfyUI 工作流目录**（`运行时.scan_workflows` + 主文件 `_scan_wf_dir`）：
  `<comfy_dir>/user/default/workflows/` 下的全部 `.json` 直接进下拉，不用再逐个「加载 .json」；
  「刷新」按钮随时重扫。目录可在 `启动器配置.json` 里加 `"comfy_workflows_dir"` 覆盖。
- **UI→API 转换器**（`运行时.ui_to_api`，配 `_ui_resolver` / `_ui_node_inputs` /
  `_ui_input_value`）：ComfyUI 网页里存的工作流是 UI 格式（nodes/links/widgets_values），
  而 `/prompt` 只收 API 扁平表 —— **此前下拉里的本地图能选但一推就死**。规则对齐前端
  graphToPrompt：部件值按 object_info 定义序对位取用；连接输入按连线解析成 `[节点id, 槽号]`；
  名字带 seed / 标了 control_after_generate 的部件多占一位"随机化选项"；旁路（mode=4）节点
  不进图、输出由同类型输入直通顶替（直通不了且下游是可选输入 → 整个省略）；Reroute 纯拐弯、
  Note/MarkdownNote 便签跳过；子图节点给明确话术（展开后再存）。转换依据 `/object_info`
  （一次会话缓存一份），选中有后台预热、推送时兜底，同一条工作流只转一回。
- **工作流备注名**：详情卡新增「备注」按钮（本地工作流才显示），弹窗起名后落盘到
  `启动器配置.json` 的 `wf_alias`（空串清除）；下拉显示名与详情卡标题换成备注名，原名保留。
- **并入筛选出的新工作流**：全盘扫了 `C:\AI\ComfyUI`，真正"有而没有"的只有 seedvr2 插件
  自带的 3 个示例（1 视频 + 2 图片）；本启动器吃视频输入，图片类 2 个筛掉，视频那个已复制进
  工作流目录（`SeedVR2-HD视频放大-示例.json`），重启启动器即可在下拉看到。
- **主文件拆分**：服务启停 / 批量任务 15 个方法拆到新模块 `服务面板.py`（App 的 mixin），
  主文件逻辑行 974 → 899（余量 26 → 101）。依赖方向不变：主 → 服务面板 → ui_kit/运行时；
  两边共享**同一个** CONFIG 字典（启动时注入引用，原地 update 不换绑定）。

### 设计要点

- **前端给名字带 seed 的 INT/FLOAT 一律追加 control_after_generate 占位**——哪怕节点定义里
  没有这个选项（SeedVR2VideoUpscaler 实测：值数组 13 位、部件只有 12 个）。只认定义里的
  control_after_generate 会整串错位。
- **被转成输入槽还连了线的部件照样占值位**（CreateVideo 的 fps：连线取值，值数组里仍留着
  它的旧值）——值位游标必须按定义序对每个部件类输入前进，连线只决定"值从哪来"。
- 转换的正确性判据是**类型对齐**：13 份真图全部转完后逐输入和 /object_info 的类型定义比对
  （INT/FLOAT/STRING/BOOLEAN/COMBO 选项集），错位立刻现形——12 份全过，唯一跳过的是子图。
- `ui_to_api` 一版写出 F(48) 复杂度，拆成 resolver / node_inputs / input_value 三层后无 D 级。

### 验证

- 行为测试 **210/210**（新增 v1.2.14 功能断言与守卫 22 条；`target.ps_quote` 引用改走
  `运行时`，子进程 NO_WINDOW 计数的取材范围改为"服务面板 + 运行时"）。
- pylint 无 E（四文件）；vulture 干净；radon 无 D 级以上；主文件逻辑行 899。
- 渲染全绿：「刷新」不裁字、与「加载 .json」同行；选并入的工作流后详情卡三按钮
  （推送 / 加入队列 / 备注）同行且都没被裁；工作流卡高 528/528 纹丝未动（零高度变更）；
  弹出浮层 / 服务卡四按钮等大等旧断言无回退。

## v1.2.13 · 2026-10-10

### 新增
- **外部拉起的 ComfyUI 也能停 / 重启**（此前一律「不是本程序拉起的，无法重启」）：
  - `运行时.find_comfy_pids()`：用 PowerShell 查 `Win32_Process`，命令行或可执行文件路径里
    带着配置的 ComfyUI 目录 / ComfyUI Python 的进程就是它（exe 更新重开后遗留的旧服务、
    用户自己开的都能找到）；`kill_pid()` 用 `taskkill /T /F` 结束进程树。
  - 「停止服务」：自己拉起的走句柄 terminate（不变）；外部的进后台线程找到进程再结束
    （PS 查询要 1~3 秒，不能卡界面）。
  - 「重启服务」：外部进程 → 先结束、等服务真退出（最多 20 秒）、再走正常启动。
  - 命令行里看不到目录的（cwd 方式启动）：列为**疑似进程只列不杀**——别的程序也可能叫
    `main.py`，自动杀会误伤；日志给出 PID 与完整命令行，确认后手动结束或把目录填进设置。
  - 「停止服务」按钮的可用条件从「仅自己拉起」放宽为「服务活着就能按」；进程没匹配上时
    点了会得到一句实话，而不是按钮灰着没法按。

### 设计要点
- 查询失败（`None`）≠ 没找到（`[]`）：话术分开。查询失败引导手动关闭；没找到且服务在响应
  → 列疑似进程；都没戏 → 明说在原终端 / 网页里关。
- **WQL 的 `%` 通配符别用 `%` 格式化拼**：`Name like '%python%'` 里的 `%p` / `%'` 会被
  Python 当格式符（实测 `ValueError: unsupported format character`），改用占位符替换。
  第一版还把占位符替换成了不带 `%` 的 `'python'`（精确匹配查不到 `python.exe`），
  靠"列出全部进程"的对照查询才抓出来。

### 验证
- 真实进程实测：造一个命令行带标记目录的哑进程 → `find_comfy_pids` 命中、`kill_pid` 杀掉；
  假标记目录返回 `[]` 不误匹配；本机真配置只命中真服务；疑似候选路径列出 2 个 `main.py`
  进程且一个没杀。
- 行为测试 186/186（v1.2.5 的 NO_WINDOW 调用点计数 7→8，新增 9 条 v1.2.13 断言）；
  pylint 无 E；radon 无 D 级；渲染六视图全绿（四按钮 144/145/145/145 全等、弹出浮层不撑布局）。

### 配套环境
- 本机当时挂着两个 ComfyUI 进程（`.venv` 的在服务 8188、uv python 的是 cwd 启动）——
  正是新功能针对的场景：升级后点「重启」即可一并接管，不用再手动找进程。

## v1.2.12 · 2026-10-10

**布局收敛：服务卡回中栏 + 下拉改弹出 + 四按钮等大。** 三件事都来自用户对右栏空间的实测反馈。

### 新增 / 改动

- **服务卡挪回中栏顶部**（v1.2.3 时应要求挪去右栏，这次按新反馈改回）：右栏"服务卡 + 工作流卡"叠高会把整排撑大、中栏下方空一片；现在右栏只剩工作流卡，中栏 = 服务卡（高度恒定，内容不变）+ 引擎滚动舞台（`weight=1` 吃剩余，内容超出就滚动）。
- **工作流下拉改成弹出浮层**（`ui_kit.Dropdown` 重写）：选项面板从"就地 pack 在卡片里"改为无边框 `Toplevel`（定位触发条正下方、同宽，下方放不下自动朝上弹）。展开 / 收起**不再改变任何布局高度**（渲染断言锁死）。旧结论"不用 Toplevel 免焦点问题"由 `grab_set` + `wait_visibility` 推翻 —— v1.2.10 的 `ask_text` 已验证这条路可靠；`_watch_expand` 整个退役。
- **服务卡四个按钮回到一行且等大**：中栏放得下了。根因是 `RButton`（Canvas）的请求宽 = 文字宽 + 内边距，`pack(expand=True)` 只平分**多余**空间 —— "停止队列任务"6 个字天生比 4 字按钮宽两个字，两排错位是必然。修法 = 四钮统一 `minwidth=112`，实测宽 144/145/145/145 全等。
- **上排高度策略重定**（`_sync_top_height`）：需求 = `max(右栏工作流卡需求 + 冗余 S(32), 中栏服务卡+引擎卡需求)`。右栏基准不随选择变化 —— `WorkflowDetail` 的详情盒改**固定高 `WF_DETAIL_H = S(336)`**（实测六套内置方案最大 320，+16 冗余），"未选择"与选中同高，选方案 / 展开下拉都不再牵着整排跳。中栏兜底是因为默认 FlashVSR 引擎卡比右栏定出的高度还高 ~77px，不兜底会把「运行放大」压到折叠线以下（v1.2.5 修过的 bug 不能回退）。
- 版本号 `APP_VER` 保持窗口标题带版本（v1.2.11 引入）。

### 验证

- 行为测试 **176/176**（4 条旧布局守卫按新不变量更新：服务卡在中栏、右栏只剩工作流卡、弹出浮层 Toplevel+grab、`_watch_expand` 已删）。
- 渲染：服务卡在中栏 / 工作流卡在右栏；四按钮宽全等 + 同一排 + 文字没被裁；**下拉展开 / 收起整排高不变**、浮层与触发条同宽；引擎卡完整可见（中栏空余 2px）；详情展开 / 最小窗口下两卡都不截断。
- 设置专项 23/23；pylint 无 E；vulture 干净；radon 无 D 级以上。

## v1.2.11 · 2026-10-10

**内置方案能直接推了 + 加载过的图能选回来 + 多一个「停止队列任务」。** 三件事来自同一轮反馈。

### 新增

- **内置方案不再只是"说明"**：`FlashVSR · 通用 2x 放大`（以及同族的 `动画 4x 放大`）现在绑定了部署脚本目录里的真实 API 图，选中即可推送 —— 原来点推送只会被劝去"先加载 .json"。
- **按素材有没有音轨自动挑图**（`运行时.probe_audio` + `pick_api`）：FlashVSR 的图有两版，只差有没有连音频线。选错会在**第一个节点**就 error（`VHS_LoadVideoPath` 的 audio 输出是惰性取流，源没音轨时 ffmpeg 直接抛 `Output file does not contain any stream`，VHS 不做降级）。现在推之前用 ffprobe 判一次：有音轨走「有声」版、没有走「无音轨」版。**判不出来一律按"有音轨"** —— 反过来会**静默丢掉原声**，那是更难发现的错。
- **推送时自动换上界面选的输入**（`运行时.apply_input`）：两版的图里都写着作者机器上的示例路径（`E:\VideoUpscale\input\test_720p_2s.mp4`），直接提交必然报"文件不存在"。现在把 `VHS_LoadVideoPath.video` 换成输入框里那份素材；**本地加载的图同样处理**（它常常也带着硬编码示例路径）。
- **按方案覆盖参数**（`运行时.apply_patch`）：同一个基础图，`动画 4x` 方案推之前会把 `FlashVSRNode.scale` 改成 4，日志写明覆盖了什么。
- **加载过的 .json 会进下拉菜单**：原来只改当前显示值，切走就再也选不回来（选项列表还是那六套内置的）。现在追加进选项（`Dropdown.set_values` + `self._local_wfs`），可以反复切换。
- **新增「停止队列任务」按钮**（在「停止服务」右侧）：一次调两个接口 —— `/interrupt` 打断正在跑的、`/queue{"clear":true}` 清掉排队中的。**先读一次 `/queue` 拿真实数量**，队列本来就空时直说"没有任务"，不报一句无意义的"已停止"。
  这个按钮**外部启动的 ComfyUI 也能用**（只走 HTTP），不像「停止服务」只能停本程序拉起的进程 —— 所以两者可用条件故意不同：`btn_stop` 要 `own`，`btn_queue` 只要 `alive`。

### 设计要点

- **图不在就直说，不假装有**：`sv_std` / `sv_max` / 两个 MiniMax 方案没有对应的本地 API 图（H3 本来就在网页里搭），它们的提示改成**指出图库在哪**（`<deploy_root>\workflows`），而不是一句"未含 API 图"让人干瞪眼。绑定关系放 `WORKFLOWS` 的 `api` 字段，**没绑就是没有**。
- **改的是内存副本**：`load_api` 只读，`apply_input` / `apply_patch` 改的是读出来的 `dict`，磁盘上的图一个字节都不动（行为测试里有一件事后比对）。
- **服务卡按钮排两行**：右栏只有 ~324 可用宽，四个按钮挤一行时「停止队列任务」（6 个汉字）的**需求宽是 100px，而平分只剩 76px** —— 文字会被按钮自己裁掉。注意它**不是"溢出卡片"**，所以只测"末按钮没超出卡片右缘"是测不出来的，得比"实际宽 vs 需求宽"。
- **顺手拆主文件**（又是硬预算逼的）：加这三个功能约 53 行，而主文件余量只有 47。把工作流详情面板整块（`_render_wf_detail`，约 70 行）搬到 `ui_kit.WorkflowDetail` —— 它本来就是纯界面拼装（内嵌面板 + 步骤列表 + 2×2 指标网格 + 动作按钮），归到控件库正好；引擎元数据表 `ENG` 由主文件传进去，`ui_kit` 依旧不 import 业务代码。**主文件 953 → 958**（余量 42），`ui_kit` 576 → 672，`运行时` 363 → 463。

### 验证

- 行为测试 **176/176**（144 → 176；新增 32 条）。其中「无音轨素材 → 挑无音轨版图」是**用 ffmpeg 现造一个无音轨 mp4 再验的**，不是正例空转。
- 渲染：六视图布局断言全过，另加针对性断言 —— 「停止队列任务」需求宽 100 / 实际宽 171（未被裁），且与「停止服务」**同一行**（y 相等）。
- 设置专项 `verify_settings.py` **23/23** 仍全过（没被这轮改动带回退）。
- 静态：pylint 无 E 级、vulture（80%）无死代码、radon 无 D 级以上（`_push_wf` 一度到 C(15)，把准备阶段归到 `_api_for` 后回到 C(13)）。

## v1.2.10 · 2026-10-10

**设置项可以改了 —— 不用再手编配置文件。** 起因是 v1.2.9 的真实检测把 `部署脚本目录 : ⚠️ 路径不存在` 摆到了台面上，但**看到了却没处改**：左栏那一栏是只读展示，要改路径得自己去找 `启动器配置.json` 手写。于是给每一项装上「打开」+「修改」两个入口。

### 新增

- **每个设置项都能改**：点「修改」（或直接点值行）弹出输入框，改完**立即生效**并写回程序同目录的「启动器配置.json」。目录项 / 文件项带「浏览…」，服务地址是纯文本；回车 = 保存，Esc = 取消。
- **「打开」按类型分派**（`运行时.open_path`）：目录 → 资源管理器打开；文件（如 `ComfyUI Python`）→ 资源管理器**打开并选中**该文件；服务地址 → 浏览器打开。路径不存在时明确提示"打不开"，不静默。
- **保存后当场复检**：写盘 → 更新 `CONFIG` → 日志写一行 `[设置] <项> = <新值>` 并紧跟该行的 ✅/⚠️ 自检结论 → 左栏整列刷新显示。改错了当场就能看见，不必重启程序。
- **面板数据与启动日志同源**（`运行时.config_items`）：设置区显示的"缺什么"就是 `probe_path` 的判定，不会出现"日志说缺失、面板说就绪"这种两边打架。

### 设计要点

- **`ui_kit.SettingsList`（数据驱动组件）+ `ui_kit.ask_text`（模态输入弹窗）**：界面层只管画，不自己判断路径对不对；`运行时` 管数据与语义（`CONFIG_FIELDS` / `config_items` / `save_config` / `open_path` / `field_label` / `field_kind`）。单向依赖不变：主程序 → `ui_kit` / `运行时`。
- **合并写入，不整份覆盖**：`save_config` 只 update 用户点过的那几项，文件里原有的 `_说明` 与其它键原样保留 —— "只保留需要改的键"这个约定不会被程序越写越满。**读不动现有文件时报错而不是覆盖**（绝不静默丢用户配置）。
- **`FLASHVSR_PS` / `SEEDVR2_PS` 两个模块级常量改成 `engine_ps()` 函数**：常量在启动时就固定了，用户改了 `deploy_root` 之后点运行还是会拿旧路径 —— 那等于"改了没法用"。这类"跟着配置走的路径"必须是函数。
- **顺手拆了主文件（硬预算逼的）**：主文件逻辑行 **995 / 余量 5 行**，加不动任何界面代码。把 `WORKFLOWS`（纯数据）、`_comfy_env`、`_gpu_by_nvidia_smi`、`_open_dir`、`_get_input` 下沉到 `运行时.py`，设置区整块交给 `ui_kit.SettingsList`。**主文件 995 → 953（余量 47）**，`ui_kit` 440 → 576，`运行时` 225 → 363。

### 验证

- 行为测试 **144/144**（127 → 144；新增 17 条：真写 JSON 验合并写入 / 坏文件不覆盖 / 面板 `note` 与自检同源 / `open_path` 空值与不存在 / 引擎路径随 `deploy_root` 现算）。
- 新增**设置项交互专项验证**（`_audit/verify_settings.py`，**23/23**）：真弹窗、真点「保存」、真写回文件、Esc 真的不落盘；并断言两个入口都**没被挤出** 174px 宽的左栏（附弹窗截图 `ui_07/08`，用 `PrintWindow` 抓窗口自身）。
- 静态：pylint 无 E 级、vulture（80%）无死代码、radon 无 D 级以上复杂度。
- 渲染：六视图布局断言全过；设置区七项**当场全是就绪色**（部署脚本已就位，见下），亮度 41.2~44.5。
- 配套环境：`C:\AI\video-upscale-deploy` 已从 GitHub（`Simiely/video-upscale-deploy`，225 KB 纯脚本）克隆到位，`02-FlashVSR` / `03-SeedVR2` 均在其中 —— v1.2.9 自检里那条 ⚠️ 因此转绿。

## v1.2.9 · 2026-10-10

**启动自检：把"打印路径"换成"真的去查"。** 起因是"电脑明明装了 ffmpeg，启动器却报没找到"，顺着查发现真正的毛病不在 ffmpeg 那一行 —— 而是**启动信息里只有 ffmpeg 做过检查，另外两项（ComfyUI 目录 / 部署脚本目录）是纯打印**。于是路径拼错、盘符变了、目录建了但里面是空的，日志都照样好看。

### 新增

- **`运行时.STARTUP_PROBES`（自检表）+ `probe_path()` + `startup_lines()`**：逐项**真实检测**，且查到**能力级**而不是目录级 —— `ComfyUI 目录` 要求 `main.py` 在、`ffmpeg` 要求 `ffmpeg.exe` 在、`部署脚本目录` 要求 `02-FlashVSR` / `03-SeedVR2` 两个引擎子目录在。目录存在但没克隆完（最常见的半成品状态）不再给假绿灯。
- **缺失原因写进日志也给左栏**：三态区分 —— `未配置`（空值）/ `路径不存在` / `缺 <具体项>`；就绪打 ✅（绿），缺失打 ⚠️ + 原因（琥珀）。启动日志逐项列出六项。
- **左栏设置区每一项下面显示的就是实测结果**：未就绪的整条转琥珀色并带上原因，不用去日志里翻。
- **PATH 兜底提示**：配置目录里缺 `ffmpeg.exe`、但系统 PATH 上另有一份时，提示会写出那份的完整路径（`（系统 PATH 上有：…）`）—— 正是"装了 ffmpeg 但没装在启动器认的位置"这种情形，照着拷过去即可。**注意：只是提示，判定不变**（配置目录缺失仍算未就绪，不给假绿灯）。

### 设计要点

- 自检是**纯函数**（`probe_path(cfg, key)` 只读盘、不写盘、无副作用），启动日志与左栏各调一次，结果必然一致。
- 实现放 `运行时.py`（纯逻辑、不 import tkinter，维持单向依赖）；主文件只留两处接线：启动日志的循环、设置区的 `marks`。
- **主文件逻辑行 994 → 995**（余量 5 行）：增量是靠删掉原来那三行硬编码打印抵掉的。**下一个功能之前必须先拆主文件**，这条依旧成立。

### 验证

- 行为测试 **127/127**（110 → 127；新增 17 条含真实文件系统造的四种状态：目录在但缺关键文件 / 补齐后转绿 / 路径不存在 / 空值未配置，另有 PATH 兜底与"不给假绿灯"两条）。
- 静态：pylint 无 E 级、vulture（80%）无死代码、radon MI 主文件 C / `运行时` A；三文件裸 `pass` 合计 0。
- 渲染：六视图布局断言全过（设置值仍在左栏、左栏通高、中栏空余 2px、日志文本区 310px、**无截断**），亮度 41.9~42.8/255。
- 运行期冒烟：实跑 8 秒存活、stderr 为空、无崩溃日志。
- **真机效果**：本机自检当场报出 `部署脚本目录 : C:\AI\video-upscale-deploy ⚠️ 路径不存在` —— 这个目录确实不存在；v1.2.8 那轮之所以没打 ⚠️，正是因为它当时根本没被检查。

## v1.2.8 · 2026-10-10

**日志落盘（旁路，默认关闭）。** 起因：v1.2.6 讲了"哪些日志会进日志区"，接着发现日志区本身有两个硬限制 —— **关窗即失**（只活在 Tk 的 `Text` 里）、**超 `MAX_LOG_LINES=2000` 裁掉最旧的行**（而被裁的恰恰是 ComfyUI 启动参数、模型加载、自定义节点失败这类最该留的信息）。加一条落盘旁路：界面照旧显示，同时把每一行写进 `logs/` 下的文件。

### 新增

- **`运行时.LogFile`**：按时间戳开新文件（`运行-2026-10-10_144000.log`）、行写入 + 定时 flush、关闭时补 flush。**任何失败都降级成"不落盘"**（`degraded` 记原因），绝不抛异常影响界面。
- **`运行时.NoopLog`**：开关关闭时的占位对象。于是日志漏斗处**不需要写 `if` 判断**，接线只有一行。
- **`CONFIG["log_dir"]`**（默认 `APP_DIR/logs`），遵循项目"路径不写死、可由同目录 `启动器配置.json` 覆盖"的约定。开关是配置文件里的 **`log_to_file`**（见下"已知取舍"）。

### 设计要点

- **只在日志漏斗处接一处**：程序自己的 `log()` 与 `_svc_reader` 读到的 `[ComfyUI]` 行都 `put` 进同一个 `logq`，由 `_drain_lines()` 统一出口。落盘调用**夹在 `strip_ansi` 与界面 `insert` 之间**，因此"文件里的行 == 界面显示的行"是**结构保证**，不靠人工对齐（实测逐行一致）。
- **flush 节流 1 秒，但首行立即落盘**（`_last_flush` 初值为 0）：崩溃时最多丢最近 1 秒，**绝不会出现"文件里一个字都没有"**。实测连写 10 行时磁盘上只有首行，1 秒后再写才补齐 —— 节流确实生效，不是每行都 sync 拖慢界面。
- **界面裁剪不影响文件**：实测写 2500 行，界面裁到 2000 行，**文件完整保留 2500 行**，被界面丢弃的第 1 行在文件里仍是第 1 行。
- 退出路径（`on_close`）flush 并关闭句柄；落盘实现放在 `运行时.py`（纯逻辑、不 import tkinter，维持单向依赖）。

### 修复

- **把"全仓库不许有裸 `except: pass`"这句话变成真的**：v1.2.7 加的守卫只扫了主文件 + `运行时.py`，但 CHANGELOG 与 AGENTS 都写的是"全仓库"。本次核对发现 `ui_kit.py` 还有 **2 处**裸 `pass`（`enable_dpi_awareness()` 里 DPI 感知的二级兜底、`init_scaling()` 里 `tk scaling` 调用失败）—— 行为本身是对的（都是"拿不到就用默认值"的降级），但没写理由。补上理由注释，**并把守卫扩到三个源文件**，现在三文件裸 `pass` 合计为 0。

### 已知取舍（重要）

- **没做界面上的开关，开关在 `启动器配置.json` 里。** 原因是硬预算：主文件加一个复选框 + 切换处理需要 13 行，会把逻辑行从 988 推到 **1001 > 1000**，直接触发 AGENTS 的"必须拆"约定。改用配置驱动后主文件只增加 6 行 → **994**。要做界面开关，得先拆主文件。

### 验证

- 行为测试 **110 条全通过**（新增 13 条：漏斗位置与顺序 / 退出关闭 / 配置驱动 / 默认关闭 / NoopLog / 真写盘逐行一致 / 界面裁剪不影响文件 / 失败降级 / 单向依赖）。
- **真机端到端 15 条全通过**（`_audit/verify_logfile_live.py`）：真 GUI 跑起来、真写盘，然后核对 **文件行数 == 界面行数且逐行内容完全一致**；另验"默认无配置 → NoopLog → 不新建任何文件"。
- **冻结后的 exe 也验了落盘**：给 `dist/` 放一份开关配置，跑 exe 后在 `dist/logs/` 实测生成 `运行-*.log`（4 行，含启动横幅与 `⚠️ 未找到` 标记，无 ANSI 残留）→ 证明冻结后 `APP_DIR` 能正确解析到 exe 目录。
- 静态：pylint 无 E 级（`E0401 tkinter` 仍是环境 artifact）；radon MI 主文件 C / `运行时` A / `ui_kit` B；vulture（80% 置信度）无死代码；主文件逻辑行 **994 < 1000**。
- 渲染：布局断言全过，亮度 40.9~44.4/255（深色正常），日志卡高 421 / 日志文本区 310px。
- **旧功能回归**：重跑 v1.2.6 建立的「ComfyUI 日志采集端到端」—— 本版改的正是日志唯一漏斗 `_drain_lines`，而 ANSI 剥离 / `\r` 不分拆 / 进度误报 / 级别上色全悬在同一处。结果无回归：ANSI 残留无、10 次 `\r` 仍落 10 行、进度终值 100%（不是 177%）、`rc=3` 如实报出、外部进程无句柄的结论不变。
- **闪窗端到端**（按"打包时必跑"的约定）：`watch_flash.py` 的 `exe` / `source` 两种模式各观测 17 秒（覆盖 3 轮 `nvidia-smi`），**新增可见控制台窗口均为 0**，主窗口正常出现。
- exe 重建：**13,296,650** 字节（v1.2.7 为 13,294,849；本版先构建于 13,297,070，`ui_kit` 补注释后重建），窗口 1277×999、亮度 40.5。

### 本轮踩到的两个坑（已记入 DEVELOPMENT）

- **Tk `get("1.0", "end")` 会比插入内容多一个隐性尾换行**：实测 `'a\nb\nc\n\n'`，按它数行数会凭空多 1 行（首次跑端到端验证就是这样误报的）。**必须用 `end-1c`**。这和已知的 `Text.count()` 返回 tuple 属同一族陷阱。
- **`APP_DIR` 取自 `sys.argv[0]`（启动者所在目录），不是模块文件位置**：所以在别的目录里跑验证脚本时，程序会去那个目录找 `启动器配置.json`。对 exe 而言正好是"exe 所在目录"，是期望行为；写验证脚本时要记得把 `sys.argv[0]` 指成主程序。

## v1.2.7 · 2026-10-10

**P1 代码质量收尾（无功能变更）。** 处理之前审计留下、一直挂着"要不要修"的几处低风险问题。

### 修复

- **`_gpu_by_nvidia_smi` 的子进程参数口径统一**：全项目其它子进程都显式带 `encoding="utf-8", errors="replace"`，只有这一条没带 —— 万一输出不是 UTF-8 就会走 `UnicodeDecodeError` 分支静默降级（结果"对"但过程不可控）。现在补齐。
- **显存探测显式判 `returncode`**：原来 nvidia-smi 以非零码退出时（`stdout` 为空），是靠 `splitlines()[0]` 抛 `IndexError` 被兜住的。改为先判 `returncode != 0` 直接返回，异常分支只留给真正的意外。
  - 顺手核对：这条 `subprocess.run` **没有** `check=` 用错（`capture_output=True, text=True, timeout=8` 本身没问题，`check` 默认就是 `False`）—— 此前的记录有误，本次如实更正。
- **3 处静默 `except Exception: pass` 补上"为什么可以静默"**：`_svc_reader`（管道被断，但紧随其后的 `p.wait()` 会把 `rc` 报出来）、`on_close` 两处（正在退出，进程可能已自行结束，此时弹窗/写日志只会比问题本身更烦人）。`运行时.write_crash` 那处原本就有说明。

### 验证

- 行为测试 **97 条全通过**（新增 4 条：子进程参数口径 / 显式判 `returncode` / **全仓库不再有裸 `except: pass`**（逐行判 `l.strip() == "pass"`）/ 静默理由确实写在代码里）。
- 静态：pylint 仅 `E0401 tkinter`（环境 artifact，9.88）；radon MI 主文件 C / `运行时` A / `ui_kit` B；CC 最高 C(11)（均为既有函数）；vulture 无死代码；主文件逻辑行 **988 < 1000**。
- 运行期冒烟：实跑源码 7 秒，进程存活、stderr 为空、未产生 `崩溃日志.log`。
- exe 重建并单独验证（**13,294,849** 字节，时间戳晚于最后一次源码改动）：窗口 1277×999、亮度 41.5、无残留进程、无崩溃日志；闪窗端到端（观测 17 秒，覆盖 3 轮 `nvidia-smi`）**新增可见控制台窗口 0 个**。

## v1.2.6 · 2026-10-10

**ComfyUI 运行日志的"保真"修复。** 起因是一个提问：「ComfyUI 的运行日志会正确加载到这个程序的运行日志区域吗？」——先去读官方源码（`app/logger.py` / `comfy/utils.py` / `main.py`）确定 ComfyUI 究竟往控制台写什么，再用一个"仿 ComfyUI 输出特征"的子进程跑**真实的 `svc_start()` 路径**实测，抓出两个真实的显示缺陷。

### 实测结论（先回答提问本身）

- **本程序启动的 ComfyUI：日志会进来，而且逐行实时**。30 行日志全部如实出现在日志区、带 `[ComfyUI]` 前缀，各标记行在 0.5~1.2 秒内出现，进程退出码也如实报出（`rc=3` 实测）。
- **已经在外部启动的 ComfyUI：日志不会进来**。`svc_start()` 探测到服务活着就直接返回（`[服务] ComfyUI 已在运行，不用重复启动`），那些输出绑在别人的终端上，本程序手里**没有句柄**。要在本程序里看日志，就得由本程序的「启动服务」把它拉起来。
- 为什么能拿到：ComfyUI `app/logger.py` 的 `setup_logger()` 用**不带 `stream` 参数**的 `logging.StreamHandler()` → 默认写 **stderr**；而本程序 `Popen(..., stderr=subprocess.STDOUT)` 把它并进同一根管道，所以照样读得到。
- `\r` 覆盖式进度（tqdm / 自定义节点）**不丢也不挤**：`Popen(text=True)` 走 Python 的通用换行，`\r` 也算行尾，所以 10 次 `\r` 更新会落成 10 行（实测），好处是看得见，代价是刷屏（由 `MAX_LOG_LINES=2000` 封顶裁剪）。

### 修复

- **日志乱码：剥掉 ANSI 转义码**。ComfyUI 新版（master `app/logger.py` 的 `ColoredFormatter`）给每条日志**无条件**加颜色码（不判断是否终端），重定向到管道照样吐 `ESC[1mESC[32m[INFO]ESC[0m`；Tk 的 `Text` 不解析转义序列，会把 ESC 显示成一个方块。截图实测：整行是 `[32m[INFO][0m Total VRAM 24564 MB` 这样的乱码。现在入日志区前统一过 `strip_ansi()`（CSI / OSC / 两字节转义都剥，没有 ESC 的行原样返回）。
  - 版本边界：release 版（v0.3.40 / v0.3.68 实测）用的是纯 `logging.Formatter`，**没有**颜色码，所以这个缺陷只在较新的 master 上暴露 —— 但剥掉是无害且面向未来的。
- **进度条被无关的 `x/y` 带偏**：`_maybe_progress` 原来对整行搜 `(\d+)/(\d+)`，实测 `Setting aspect ratio to 16/9` 会把百分比标签写成 **177%**（`(0.0001/0.0002)`、`显存 7.6/12.0G` 同理）。现在：① 优先取 `n%`；② 分数要求 `a ≤ b`；③ 分数前不能是数字或小数点（挡掉小数）；④ 写入统一走 `_set_pct()` 夹到 0~100。
- **`[ERROR]` / `[WARNING]` 行原先被涂成灰色**：`_tag_for` 只认中文关键词（"失败/错误"），而 ComfyUI 是英文日志 —— `[ComfyUI] [ERROR] xxx` 落到 `[ComfyUI]` 前缀分支变灰。现在**先看级别标记**：`[ERROR]`/`[CRITICAL]` → 红，`[WARNING]` → 黄，`[INFO]`/`[DEBUG]`/`[DETAIL]` → 灰。

### 变更

- **日志行解析（清洗 / 进度 / 级别 / 着色规则）整体下沉到 `运行时.py`**：`strip_ansi` / `progress_pct` / `log_level` / `tag_for` 都是纯文本逻辑、与 tkinter 无关。主文件因此减掉 `_tag_for` 的 13 行规则与两条正则，`import re` 也不再需要。
  - 原因：本次改动后主文件逻辑行到了 1001，触发 AGENTS「单文件逻辑行超过 1000 就拆」的硬约定。拆完 **996 → 986**；`运行时.py` 逻辑行 126。
  - 分层保持：`log_level()` 只返回语义（`error`/`warning`/`info`/`detail`），`tag_for()` 返回界面约定的标签名，**具体配色仍由界面层的 `tag_config` 决定**。

### 验证

- 行为测试 **93 条全通过**（新增 20 条：ANSI 四类序列的剥除 / 入日志前必过 `strip_ansi` / `[ERROR]` 与 `[WARNING]` 上色 / 中文关键词与 `[工作流]` 前缀规则未丢 / `16/9`、`0.0001/0.0002`、`7.6/12.0G` 都不动进度条 / 真进度行优先取百分比 / 无百分号时 `x/y` 仍可用 / 源头夹到 100 / `progress_pct` 与 `log_level` 是纯函数 / 解析规则已下沉）。
- **端到端实测**（`_audit/test_comfy_log.py`）：仿 ComfyUI 子进程 → 真实 `svc_start()`，**修复前后各跑一遍对照** —— ANSI 转义字符「有 → 无」；30 行日志全部如实进入；进度条终值 100%；`rc=3` 如实报出；外部已启动的场景确认「不拉进程、无 `[ComfyUI]` 日志」。
- **渲染验证**：日志卡截图对照（修复前 `[32m[INFO][0m` 方块乱码 → 修复后 `[ComfyUI] [INFO] Total VRAM ...` 干净可读），亮度 41.7/255（深色合规）；`shot_ui.py` 全套落点/防截断断言与 v1.2.5 完全一致（日志文本区 310px、中栏空余 2px、工作流卡 483=483）。
- 静态：pylint 仅 `E0401 tkinter`（审计 venv 无 tkinter 的环境 artifact，评分 9.88）；radon MI 主文件 C / `运行时.py` **A** / `ui_kit` B；CC 最高 C(11)（均为既有函数，新增函数全 A(1)）；vulture 无死代码；主文件逻辑行 **986 < 1000**。
- 运行期冒烟：实跑源码 7 秒，进程存活、stderr 为空、未产生 `崩溃日志.log`。
- exe 单独验证（`dist/VideoLauncher.exe`，**13,291,949** 字节 / 时间戳晚于最后一次源码改动；v1.2.5 基准 13,293,618）：窗口 1277×999、亮度 41.5、无残留进程、无崩溃日志；并复跑闪窗端到端（`watch_flash.py exe`，观测 17 秒覆盖 3 轮 `nvidia-smi`）—— **新增可见控制台窗口 0 个**。

## v1.2.5 · 2026-10-10

**修「打开后一直闪窗口」+ 运行日志从 4 行放到 25 行 + 抽 `运行时.py`。** 用户反馈的四个问题：日志太矮、上方空太多、中栏"引擎由左侧切换"小标题多余、打开程序一直闪窗口然后关闭。

### 修复

- **「一直闪窗口」的根因：无控制台程序里 spawn 控制台子进程**。exe 是 `console=False` 的 GUI 程序，而 `nvidia-smi`（探测线程**每 5 秒**调一次）、`powershell`、ComfyUI 的 `python` 都是控制台程序 —— Windows 会给它们各开一个可见控制台窗口，于是桌面不停闪黑窗。现在 3 处子进程全部带 `creationflags=CREATE_NO_WINDOW`。
  - 实测对照（真实程序跑 16~18 秒，覆盖 3 个探测周期）：**修复前新增 3 个可见控制台窗口，修复后 0 个**（源码与 exe 各一次）。
- **上排高度自适配**：原来上排 `rowconfigure(0, weight=1)` 把剩余高度全吃掉 —— 实测上排中栏空 137px、右栏空 258px，**日志文本区只剩 84px（约 4 行）**。改为上排不给 weight、高度由 `_sync_top_height()` 实测内容后写回 `minsize`；下排 `weight=1` 吃掉剩余。日志文本区 **84 → 310px（约 25 行）**；选中工作流（右栏最高状态）165px；最小窗口 + 选中工作流 145px。
- **窗口高度 900 → 960**（`minsize` 880 → 940），并用 `min(设计值, 屏幕可用区)` 夹住 —— 高分屏下 `S()` 会放大（125% 时 `S(900)=1125`），不夹的话 1080p 屏上窗口底部（运行日志）会被顶到屏幕外。
- **修「工作流卡被压到 268px（需要 483）」**：`winfo_reqheight()` 在 Tk 几何计算（idle 任务）完成前是**旧值**（实测选中工作流后立刻读 263、跑一次 idle 才 500），自适配用旧值算小了需求，且没有任何后续事件会纠正 → 底部「推送到 ComfyUI / 加入队列」掉出可视区。现在实测前先 `update_idletasks()`，并用 `_syncing` 挡重入。
- **右栏需求改用真实布局位置计算**（`子控件.y − 容器.y + 子控件.reqheight()`）：手写 `服务卡 + S(14) + 工作流卡` 漏算了工作流卡自己的底部 pady，需求少算 14px，容器装不下时 pack 会把最后一个控件压矮。顺手去掉工作流卡的底部间距（行间距由日志行的 pady 提供）。
- **`_drain_log` 加 `try/finally`**：原来任何一个后台回调抛异常都会让 `root.after` 不再续上，日志与状态刷新**永久停摆**（v1.1.2 那类静默故障）。现在保证重排程，单个回调坏掉只记一笔。
- **打包关闭 UPX**（`upx=True` → `False`）：UPX 压缩过的单文件 exe 更像"自解压壳"，是安全软件误报的主要诱因（表现为"进程被拦 → 窗口一闪就关"），还可能破坏引导流程。代价只有 +0.005% 体积（13,286,917 → 13,293,618 字节）。

### 变更

- **删掉中栏「引擎 · 由左侧导航切换」小标题**（用户要求）：引擎卡自己有标题，这行只白占 31px，而且"由左侧导航切换"是给开发者看的说明。随之删掉只此一处使用的 `_section()`。
- **抽出 `运行时.py`**（与界面无关的运行时支撑，约 105 行 / 逻辑行 73）：`NO_WINDOW`、`ps_quote`、绕代理的 `http_json` / `http_post_json`、崩溃落盘 `install_crash_log` / `watch_tk_errors` / `write_crash`。**不 import 业务代码，也不 import tkinter / ui_kit**（单向：主程序 → 运行时）。
  - 原因：AGENTS 硬约定"单文件逻辑行超过 1000 就拆"，本次改动后主文件到了 1008；拆完回到 **984**。这些内容放进 `ui_kit` 会污染"自绘控件库"的职责。
  - 顺手收口：`comfy_alive()` / `_probe_once()` / `_push_wf()` 三处各写一遍的 `try/except + NO_PROXY_OP` 统一成 `rt.http_json()` / `rt.http_post_json()`。
- **崩溃落盘**（`console=False` 的 GUI 程序 `sys.stderr` 是 `None`，闪退时零信息）：`sys.excepthook` + `threading.excepthook` + Tk 回调三处兜底，统一追加写 exe 同目录的 **`崩溃日志.log`**。`main()` 改成 `install_crash_log()` → 建 root → `watch_tk_errors(root)`。
- **`nvidia-smi` 缺失后就记住不再调用**，避免每 5 秒白起一个进程（也少给杀软启发式扫描留特征）。

### 验证

- 行为测试 **73 条全通过**（新增 20 条：`NO_WINDOW` 逐调用点核对 / nvidia-smi 不可用不再起进程 / 崩溃落盘三处兜底 / spec 关闭 UPX / `_drain_log` 的 `try/finally` / 单个回调不拖垮心跳 / 小标题与 `_section` 已删 / 上排去掉 weight / 实测写回 minsize / 三处触发点 / 下拉展开触发重测 / 2px 去抖 / `_ui_ready` 门闸 + `_syncing` 防重入 / 实测前先 idle / 右栏需求按真实布局算 / 工作流卡无底部间距 / 逻辑行 <1000 / 新模块 AST 依赖方向 / 无裸 urlopen / 主文件不再依赖 urllib+traceback）。
- **闪窗端到端验证**：真实程序（源码用 `pythonw` 跑、exe 直接跑）观测 16~18 秒，用 `EnumWindows` 数 `ConsoleWindowClass` 可见窗口 —— 修复前 **3 个**、修复后 **0 个**（反向对照用的 `git show HEAD:` 旧版）。
- **崩溃落盘验证**：故意在 Tk 回调 / 后台线程里 `raise`，确认都写进日志；`after(0)/(1)/(10)/(150)` × 「有无 App」8 种组合 **8/8 都记到**。
- 渲染实测（截图 + 落点断言 + 防截断）：中栏空余 **137 → 2px**；日志文本区 **84 → 310px**；日志卡仍与中栏左缘 / 右栏右缘逐像素对齐；默认窗口与最小窗口下**工作流卡 483=483、引擎卡完整**；服务卡三个按钮未被挤出；左栏仍通高。
- 静态：pylint 仅 `E0401 tkinter`（审计 venv 无 tkinter 的环境 artifact）；radon MI 主文件 C(5.33) / `运行时.py` **A(76.93)** / `ui_kit` B(18.71)；CC 最高 C(11)；vulture 无死代码；主文件逻辑行 984 < 1000。
- exe 单独验证：`dist/VideoLauncher.exe`（13,293,618 字节）窗口 1277×999、亮度 41.4、无残留进程、无崩溃日志产生。

## v1.2.4 · 2026-10-10

**运行日志移到中栏 + 右栏下方、横跨这两列。** 上排＝左栏（导航 + 设置）/ 中栏（引擎）/ 右栏（服务 + 工作流），下排＝一整条运行日志。

### 变更

- `_build_ui()` 改成 2×3 网格：上排三栏，下排日志 `row=1, column=1, columnspan=2`（横跨中栏 + 右栏），左栏 `rowspan=2` 保持通高。
- 右栏原 `_build_logpane()` 拆成 **`_build_right()`**（服务卡 + 工作流卡）与新的 **`_build_logpane()`**（横跨两列的日志卡）。
- 下排高度用 `rowconfigure(1, minsize=S(180))` 固定，并给日志文本 `height=4`（否则 Tk `Text` 默认 24 行的请求高度会把下排顶高）。
- 窗口尺寸按内容需求倒推：1260×830 → **1260×900**，`minsize` 1040×790 → **1040×880**。

### 修复

- **中栏引擎卡被下排挤到截断**：「运行放大」落到折叠线以下（渲染实测 引擎卡底 540 > 中栏可视底 469）。按需求高度重算窗口尺寸后 → 引擎卡底 628 / 可视底 838。
- **右栏工作流卡被压扁**：高 420 < 需要 483，底部「推送到 ComfyUI / 加入队列」两个按钮被吞掉。现在默认窗口与最小窗口下都是 **483/483 完整**。

### 验证

- 行为测试 **50 条全通过**（新增 6 条：日志由 `_build_ui` 直接铺在下排 / `columnspan=2` / 左栏 `rowspan=2` / 下排 `minsize` + `Text(height=4)` / 窗口尺寸倒推 / 右栏只剩服务卡 + 工作流卡）。
- 渲染实测：日志卡 x=(372,1385) 与「中栏左缘 / 右栏右缘」**逐像素对齐**（确实跨两列）；日志位于引擎卡与工作流卡下方；日志卡高 195；左栏仍通高。
- **新增防截断断言**（默认窗口 + 最小窗口各测一次）：默认窗口 引擎卡完整 ✓ / 工作流卡 483=483 ✓；最小窗口（1040×880）同样 ✓ —— 这条正是本次抓到截断缺陷的手段。
- exe 单独验证：`dist/VideoLauncher.exe`（13.29 MB）窗口 1277×939、亮度 39.4、无残留进程。

## v1.2.3 · 2026-10-10

**三栏各归其位：左＝导航 + 设置（常驻），中＝引擎参数，右＝服务 + 工作流 + 日志。** 同时去掉中栏那排重复的引擎切换按钮。

### 变更

- **设置常驻左栏下方**：原来「设置是左导航项、点它在中栏单独刷出设置卡」的交互取消（点导航后中栏只剩设置卡、看着像另开了一页）。现在设置直接排在左导航之下、常显不滚动；左栏可用宽只有 ~174px，故每项重排为「标签行（右侧挂"打开"文字链接）+ 值行（自动换行）」。
- **ComfyUI 服务卡从中栏置顶挪到右栏、工作流卡上方**：右栏自上而下＝**服务 → 工作流 → 日志**。右栏 ~324px 放不下一整行，拆成三行：状态行（圆点 + 标题 + 运行徽标，右端版本·显存）+ 地址行 + 等宽按钮行（启动服务 / 打开网页 / 停止服务）。
- **版本·显存挪回服务卡**：它原先挂在日志标题行（当时中栏服务条太窄），服务卡搬到右栏后跟着服务走；日志标题行只剩「运行日志 / 清空」。
- **删掉中栏的引擎切换按钮**：左导航已经承担"切引擎"，两处入口重复、还占掉首屏高度。`_select_nav()` 现在直接 `_render_engine()`，`tab_btns` / `_select_engine()` 一并移除（中栏只剩「引擎」小标题 + 引擎卡）。

### 验证

- 行为测试 **44 条全通过**（新增 7 条：设置构建在左栏 / 中栏已无设置卡 / 服务卡构建在右栏 / 右栏顺序 服务→工作流→日志 / `_select_nav` 无 settings 分支 / 引擎切换按钮已移除 / 切引擎只剩导航一个入口）。
- 渲染实测（不是"看着像"）：左导航项 = `['flashvsr','minimax','seedvr2']`；设置值标签 x=350 落在左栏区间 (350,524)、中栏查无设置值；中栏子控件数 = **2**（小标题 + 引擎卡）；服务卡 y=**357** < 工作流卡 y=**499** < 日志 y=**826**；服务卡末按钮右缘 = 卡片右缘（未被挤出）；深色亮度 41~45/255。
- 左栏特写截图 228×799（`_audit/ui_06_sidebar.png`）单独留证。

## v1.2.2 · 2026-10-10

**布局调整：把「加载工作流」区域从中间栏移到右栏、放在运行日志上方。** 中栏因此只保留服务条 + 引擎参数，右栏成为「工作流（常显）→ 运行日志」上下两段。

### 变更

- **右栏改为上下两段**：上＝工作流卡（选择 / 加载 .json / 详情面板，**常显不滚动**），下＝运行日志卡（含进度条，占满剩余高度）。右栏宽度 312 → **360**。
- **中栏只剩服务条 + 引擎区 + 设置卡**，滚动舞台内容更聚焦；默认窗口宽度 1180 → **1260**（保证顶栏 URL 在右栏变宽后仍能完整显示），`minsize` 1000×640 → **1040×640**。
- **工作流卡按窄栏重排**：标题行（图标 + 标题 + 「加载 .json」）/ 下拉独占一行 / 节点数小字一行；详情面板正文换行宽度 560~600 → **250**，头部徽标改靠右、名称可换行，节点/输入/输出/目标 4 项由横排改为 **2×2 网格**，「推送到 ComfyUI / 加入队列」改为等宽拉伸。

### 修复

- **引擎卡底部的跳转链接语义失效**：原链接是「从工作流库选择 →」并 `_scroll_to(wf_card)`，但工作流卡已固定在右栏、不在滚动舞台里，滚动定位没有意义。改为「工作流选择在右栏上方 ↑」+ `_flash_wf()` —— 用一次描边闪烁提示位置（`ui_kit.RoundedFrame` 新增 `set_border()`）。

### 验证

- 行为测试 **37 条全通过**（新增 4 条：工作流卡构建在右栏 / 排在日志卡之前 / 不再滚动定位 / `set_border` 存在）。
- 渲染验证实测：`舞台宽 = 639`、`日志栏宽 = 360`、`工作流卡 y=71 < 日志 y=398`、`归右栏 = True`、顶栏三按钮未被挤出（末按钮右缘 = 卡片右缘 = 887）、深色亮度 44~46/255。

## v1.2.1 · 2026-10-10

**精简左导航：去掉「服务 / 工作流」两项** —— 这两块在中栏本来就常显（服务状态条置顶不滚动、工作流卡是舞台首屏第一张卡），导航项属于重复入口。

### 变更

- **左导航只剩「引擎 + 设置」**：`FlashVSR / SeedVR2 / MiniMax H3 ── 设置`。导航只保留「会切换中栏内容」的入口。
- **启动不再自动滚动**：原 `_select_nav("flashvsr")` 会把中栏滚到引擎参数卡、把工作流卡顶出视野。改为 `_select_nav("flashvsr", scroll=False)` —— 只选中默认引擎、停留顶部，保证「服务条 + 工作流卡」首屏可见。`_select_nav(key, scroll=True)` 新增 `scroll` 开关。
- **「从工作流库选择 →」改为纯滚动**：原走 `_select_nav("workflow")`（会连带清空左导航高亮），现在直接 `_scroll_to(self.wf_card)`，不动导航态。

### 修复

- **左导航高亮与引擎标签可能不一致**：从工作流下拉选一套内置工作流时，引擎标签会切到该工作流所属引擎，但左导航仍停在旧项。改为 `_select_nav(wf["engine"], scroll=False)` 同步高亮（不滚动，避免把刚展开的详情面板甩出视野）。

### 验证

- 行为测试 **33 条全通过**（新增 6 条守卫：左导航项集合、启动不滚动、工作流链接不走导航、`scroll` 开关、工作流同步高亮）。
- 渲染验证实测：`左导航项 = ['flashvsr','minimax','seedvr2','settings']`、`启动滚动位置 = 0.0`、顶栏三按钮未被挤出（末按钮右缘 1063 = 卡片右缘 1063）。

## v1.2.0 · 2026-10-10

**UI 重构：按 `ui-redesign` 分支的深色设计稿（`redesign/video_launcher_sidebar.html`）把界面整体重写为「三栏控制台」。**
纯 tkinter 自绘（无第三方依赖不变），业务逻辑与 `.ps1` 调用契约完全保留。

### 新增

- **深色 Fluent 三栏布局**：左导航（服务 / 工作流 / FlashVSR / SeedVR2 / MiniMax H3 / 设置）+ 中内容（服务状态卡置顶 + 工作流卡 + 引擎标签切换单卡 + 设置卡）+ 右日志栏（含进度条）。配色按设计稿令牌：背景 `#15171c` / 卡片 `#232730` / 蓝 `#4a9eff` / 紫 `#b389f0` / 青 `#34d3b0`。
- **自绘控件库 `ui_kit.py`**：圆角卡片（`RoundedFrame`，Canvas 画底 + stipple 阴影）、圆角按钮（`RButton`）、内联下拉（`Dropdown`）、互斥胶囊（`ChipRow`）、复选框（`CheckBox`）、圆角进度条（`ProgressBar`）、导航项（`NavItem`）。
- **工作流卡**：6 套内置工作流下拉（含节点步骤详情面板：节点序号 / 输入输出 / 目标）+「加载 .json」解析本地 ComfyUI 工作流的节点数 +「推送到 ComfyUI / 加入队列」（对已加载的 API 图 POST `/prompt`）。
- **任务进度条**：从日志行解析 `x/y` 或 `n%` 驱动右栏底部进度条。
- **日志着色**：成功绿 / 工作流青 / 警告琥珀 / `[ComfyUI]` 暗灰 / 任务标题高亮。
- **DPI 感知**：`SetProcessDpiAwareness` + 按实际 DPI 换算 `SCALE`，高分屏不再发虚。
- **按钮语义**：顶栏主按钮随状态在「启动服务 / 启动中… / 重启服务」间切换；新增 `svc_restart()`（先停后起，轮询等服务真正退净再拉起）。

### 变更

- **模块拆分**：按 `AGENTS.md`「单文件交付，超阈值才拆分」的约定，把自绘控件抽到 `ui_kit.py`；主程序从 1495 行降到 1035 行（逻辑行 890 < pylint 默认模块上限 1000）。
- **不再使用 ttk**：`ttk.Notebook` 页签 → 引擎标签切换单卡；`ttk.ScrolledText` → 自绘日志栏（保留 `MAX_LOG_LINES` 裁剪）。
- 显存 / 版本信息从顶栏移到右栏标题行（避免窄窗口把顶栏按钮挤出边界）。

### 修复

- **跨线程调用 `root.after`（P0，本版引入、本版修复）**：探测/任务线程里直接调 `root.after` 会抛 `RuntimeError: main thread is not in main loop`，导致状态刷新/按钮态失效。改为后台线程只往 `uiqueue` 投递回调、由主线程 `_drain_log` 心跳统一排空。由渲染验证（截图脚本）捕获。
- **窄窗口顶栏按钮被挤出卡片**：原按 `pack(side="left")` 顺序分配，URL 撑满后把「打开网页 / 停止服务」推出边界。改为按钮组先 `side="right"` 占位、URL 再吃剩余宽度。
- **Tk 不接受 `"transparent"` 颜色名**：把 `None / "transparent"` 归一化成「无描边」，避免 `unknown color name "transparent"` 抛错。

### 已知限制

- 同 v1.1.2（仅 Windows；H3 参数在网页里调）。
- 主程序 radon 可维护性指数仍为 C（890 逻辑行的单类 GUI，Halstead 体积天然偏高）；如需进一步改善，可再把 `App` 的卡片构建方法外移。

## v1.1.2 · 2026-10-10

### 修复

- **`_drain_log` 日志裁剪会抛 `TypeError`（P0）**：v1.1.0 用 `int(self.txt.count("1.0", "end", "lines"))` 统计行数，但 Tk 的 `Text.count()` **返回 tuple 而非 int**，`int()` 直接抛 `TypeError`。该异常发生在 `root.after` 回调里、且未被捕获，会**中断 `_drain_log` 的自我重排程 → 日志刷新整个停摆**（首屏之后不再刷新）。改为自维护计数器 `self._log_lines`，不依赖 `Text.count()` 的返回类型。
- 该 bug 由**运行期冒烟测试**（实跑源码/exe）捕获 —— 与 v1.1.1 的静态审计（pylint）互补，说明两类检查缺一不可。

## v1.1.1 · 2026-10-10

### 修复

- **`_probe_once` 引用未定义变量 `alive`（P0）**：v1.1.0 改动按钮态时引入了 `alive` 却未定义，该函数每 5 秒在后台探测线程运行，会在第 420 行抛 `NameError`，导致「启动/停止」按钮状态管理整条失效（线程静默死亡）。已补 `alive = False`（try 前初始化为「未运行」）与 `alive = True`（探测成功后置真）。由静态审计（pylint `E0602: Undefined variable 'alive'`）捕获。

## v1.1.0 · 2026-10-10

稳定性与性能加固（无新功能、无破环性变更，零第三方依赖不变）。

### 修复

- **防双击启动连点起多个 ComfyUI 进程**：新增 `_svc_starting` 启动中锁，`svc_start()` 在就绪前二次点击直接返回；锁在「就绪 / 进程退出 / 5 分钟超时」三处统一解除，避免首个进程句柄被覆盖成孤儿进程。
- **修外部进程时「停止服务」按钮被误启用**：`_probe_once` 改为仅当「自己拉起的进程仍在跑」(`own`) 才启用「停止」，且「启动」按钮在启动中 / 已运行时禁用；外部启动的 ComfyUI 不再误导用户点无效按钮。
- **配置读取文件句柄泄漏**：`启动器配置.json` 读取改用 `with` 上下文管理器。

### 优化

- **日志区无上限增长**：`ScrolledText` 超出 `MAX_LOG_LINES = 2000` 行时自动裁剪最旧行，避免 SeedVR2 等 20+ 分钟任务日志无限堆积、插入与 `see("end")` 越来越慢、内存只涨不跌。

### 已知限制

- 同 v1.0.0（仅 Windows；H3 参数在网页里调）。

## v1.0.0 · 2026-09-30

首个归档版本（源码取自本机 2026-09-30 交付物，此前未纳入版本管理）。

### 新增

- Tkinter 单窗口 GUI：ComfyUI 服务状态条（版本 + 显存，5 秒刷新）+ 三方案页签 + 实时日志区
- 服务控制：一键启动 / 停止 ComfyUI（`--disable-pinned-memory --disable-async-offload --reserve-vram 1`），就绪后自动打开网页
- 页签 ① FlashVSR：文件 / 文件夹输入、模式（tiny / tiny-long / full）、倍数（2 / 3 / 4）、编码（h264 / h265 / nvenc）、服务未跑自动拉起
- 页签 ② SeedVR2：档位（12g / 16g / 24g）、目标短边（720 / 1080）、覆盖已有输出开关
- 页签 ③ MiniMax H3：启动服务并打开网页（参数在网页工作流里调），附实测参数与显存峰值提示
- 子进程全异步 + 日志实时回传，任务进行中禁用开跑按钮，退出前二次确认
- 全部路径可通过程序同目录的 `启动器配置.json` 覆盖
- 打包配置 `VideoLauncher.spec`（单文件 / 无控制台窗口 / UPX）

### 已知限制

- 仅 Windows（依赖 `os.startfile`、`nvidia-smi`、PowerShell）
- H3 的工作流需自行在 ComfyUI 中搭建；启动器不代管 H3 参数
