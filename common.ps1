<#
  common.ps1 —— 两套方案共用的配置与工具函数
  用法：在其它脚本中通过  . "$PSScriptRoot\..\common.ps1"  引入
#>

# 注意：python/git/curl 等原生命令把普通日志写到 stderr 是常态，
# Stop 会把这些日志当成终止性错误（实测会让 ComfyUI 节点自检、SeedVR2 CLI 自检误判失败）。
# 脚本里真正的失败都用显式 throw 或 $LASTEXITCODE 判定，不依赖 Stop。
$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}

# ================= 可按需修改的路径 =================
# 程序与模型：体积不大但读取频繁 -> 建议放 SSD
$Global:UPSCALE_ROOT = 'C:\AI'
# 视频素材与输出：体积大、顺序读写即可 -> 建议放机械盘
$Global:UPSCALE_IO   = 'E:\VideoUpscale'
# ====================================================

# HuggingFace 下载端点。国内直连 huggingface.co 基本不通，默认走 hf-mirror.com 镜像。
# 想换回官方源：先设置环境变量 HF_ENDPOINT=https://huggingface.co 再运行脚本。
$Global:HF_ENDPOINT = if ($env:HF_ENDPOINT) { $env:HF_ENDPOINT } else { 'https://hf-mirror.com' }
# ComfyUI 服务地址（方案二走 HTTP API 批量放大时用）
$Global:COMFY_URL = 'http://127.0.0.1:8188'

# 完整版 ffmpeg 的候选路径（支持通配符）。
# 候选① 是**推荐落点**：把完整版 ffmpeg.exe + ffprobe.exe 放到 <UPSCALE_ROOT>\ffmpeg\bin\，
# 解析就变成确定的，不再取决于是不是恰好有别的软件往 PATH 里塞了一个。
#
# 【2026-09-30 更正】早期这里写「TRAE 自带的 ffmpeg 是 --disable-everything 精简构建」——
# 那是**过时且错误**的判断。实测 %APPDATA%\TRAE SOLO CN\...\app\ffmpeg\ffmpeg.exe 是
# gyan.dev 8.1-full 构建，rawvideo / libx264 / libx265 齐全，同目录还有 ffprobe.exe。
#
# 真正会让 SeedVR2 失败的**不是** ffmpeg 不完整，而是两件事叠加：
#   ① inference_cli.py 写死了裸命令 ffmpeg（校验 shutil.which，编码 subprocess.Popen），
#      没有 --ffmpeg_path 之类的参数，**只认 PATH**；
#   ② 某些宿主（AI agent 的执行环境）在创建子进程时用**固定快照重写环境**，
#      于是运行时改 $env:PATH —— 也就是 Enable-FfmpegOnPath 干的事 —— **传不到子进程**。
# 表现：脚本日志打印了正确的 ffmpeg 路径，CLI 仍报
# `--video_backend ffmpeg requires ffmpeg in PATH`。
# 处置：把 ffmpeg 放到候选①，并把该目录写进**用户级** PATH（注册表级，改完开新终端）。
#       运行在普通终端里时，Enable-FfmpegOnPath 的注入本来是有效的，两种机制互为兜底。
#
# 脚本按「FFMPEG_PATH 环境变量 → PATH → 下面这些候选」的顺序找能用的那个。
# 换机器请改这里，或用环境变量 FFMPEG_PATH 直接指定。
$Global:FFMPEG_CANDIDATES = @(
  (Join-Path $UPSCALE_ROOT 'ffmpeg\bin\ffmpeg.exe'),
  (Join-Path $env:APPDATA 'TRAE SOLO CN\ModularData\ai-agent\vm\tools\app\ffmpeg\ffmpeg.exe'),
  (Join-Path $env:USERPROFILE '.workbuddy\binaries\ffmpeg\*\bin\ffmpeg.exe')
)

$Global:COMFY_DIR   = Join-Path $UPSCALE_ROOT 'ComfyUI'
$Global:COMFY_VENV  = Join-Path $COMFY_DIR '.venv'
$Global:COMFY_PY    = Join-Path $COMFY_VENV 'Scripts\python.exe'
$Global:COMFY_NODES = Join-Path $COMFY_DIR 'custom_nodes'
$Global:COMFY_MODEL = Join-Path $COMFY_DIR 'models'
$Global:INPUT_DIR   = Join-Path $UPSCALE_IO 'input'
$Global:OUTPUT_DIR  = Join-Path $UPSCALE_IO 'output'

# ================= 版本锁（可复现部署） =================
# versions.json 是唯一版本来源：安装脚本默认按这里装已验证的版本；
# 加 -Latest 才追远端最新，自检通过后把新版本回写本文件。
$Global:VERSIONS_FILE = Join-Path $PSScriptRoot 'versions.json'

function Get-Versions {
  <# 读 versions.json（缓存到 $Global:VERSIONS）。 #>
  if ($Global:VERSIONS) { return $Global:VERSIONS }
  if (-not (Test-Path $VERSIONS_FILE)) { throw "缺少版本锁文件：$VERSIONS_FILE" }
  $Global:VERSIONS = Get-Content $VERSIONS_FILE -Raw -Encoding UTF8 | ConvertFrom-Json
  return $Global:VERSIONS
}

function Get-VersionPin {
  <#
    作用：取某个分区的锁定值。
          Get-VersionPin -Section comfyui
          Get-VersionPin -Section nodes -Name seedvr2_videoupscaler
          Get-VersionPin -Section hf -Name numz/SeedVR2_comfyUI
  #>
  param([Parameter(Mandatory = $true)][string]$Section, [string]$Name = '')
  $v = Get-Versions
  $obj = $v.$Section
  if ($null -eq $obj) { return $null }
  if (-not $Name) { return $obj }
  $prop = $obj.PSObject.Properties[$Name]
  if (-not $prop) { return $null }
  return $prop.Value
}

function Set-VersionLock {
  <#
    作用：把实测成功的新版本回写 versions.json。
          只改版本值和 verified_at，不动其它条目；写回时统一 LF，无 BOM。
  #>
  param(
    [Parameter(Mandatory = $true)][string]$Section,
    [string]$Name = '',
    [Parameter(Mandatory = $true)][string]$Value,
    [ValidateSet('commit', 'tag')][string]$Field = 'commit',
    [string]$Describe = ''
  )
  $v = Get-Versions
  $obj = $v.$Section
  if ($null -eq $obj) { throw "versions.json 缺少分区：$Section" }
  if ($Name) {
    $prop = $obj.PSObject.Properties[$Name]
    if (-not $prop) { throw "versions.json 缺少条目：$Section.$Name" }
    if ($prop.Value -is [string]) {
      $prop.Value = $Value                  # hf 分区就是纯 revision 字符串
    } else {
      $prop.Value.$Field = $Value
      if ($Describe) { $prop.Value.describe = $Describe }
    }
  } else {
    $obj.$Field = $Value
    if ($Describe) { $obj.describe = $Describe }
  }
  $v.verified_at = (Get-Date -Format 'yyyy-MM-dd')

  $json = $v | ConvertTo-Json -Depth 10
  $json = $json -replace "`r`n", "`n"
  # 先写临时文件再原子替换：写到一半断电/被杀时，旧 versions.json 仍然完整
  $tmp = "$VERSIONS_FILE.tmp"
  [IO.File]::WriteAllText($tmp, $json + "`n", (New-Object Text.UTF8Encoding($false)))
  Move-Item -Path $tmp -Destination $VERSIONS_FILE -Force
  $Global:VERSIONS = $null
  $shown = if ($Field -eq 'commit' -and $Value.Length -ge 7) { $Value.Substring(0, 7) } else { $Value }
  Write-Detail "版本锁已回写：$Section$(if ($Name) { '.' + $Name })$(if ($Field -eq 'commit') { ' ' + $shown } else { ' ' + $Value })"
}

function Get-GitHead {
  param([Parameter(Mandatory = $true)][string]$Path)
  $h = & git -C $Path rev-parse HEAD 2>$null
  if ($LASTEXITCODE -ne 0) { return '' }
  return "$h".Trim()
}

function Get-GitDescribe {
  param([Parameter(Mandatory = $true)][string]$Path)
  $d = & git -C $Path describe --tags --always 2>$null
  if ($LASTEXITCODE -ne 0 -or -not $d) { return '' }
  return "$d".Trim()
}

function Test-GitDirty {
  <#
    只看「已跟踪文件」的改动：未跟踪文件（用户自己放的脚本、配置）不影响 checkout，
    也不该阻止更新。已跟踪文件被改过才真的会被覆盖，必须拒绝。
  #>
  param([Parameter(Mandatory = $true)][string]$Path)
  $s = & git -C $Path status --porcelain --untracked-files=no 2>$null
  return [bool]("$s".Trim())
}

function Get-GitUrlCandidates {
  <#
    作用：给 GitHub 仓库地址生成「直连 → 国内镜像」候选列表（v1.10.1）。
          本机实测 github.com 会间歇性 443 超时；ghproxy.net / gh-proxy.com 可直连。
          非 github.com 的地址原样返回。
  #>
  param([Parameter(Mandatory = $true)][string]$Url)
  $list = @($Url)
  if ($Url -match '^https?://github\.com/([^/]+/[^/]+?)(?:\.git)?/?$') {
    $slug = $Matches[1]
    foreach ($prefix in @('https://ghproxy.net/https://github.com/', 'https://gh-proxy.com/https://github.com/')) {
      $list += ($prefix + $slug + '.git')
    }
  }
  return $list
}

function Update-GitRepo {
  <#
    作用：把已有 git 目录更新到远端 HEAD（或指定 commit）。
          只在工作区干净时执行；有未提交改动直接拒绝，绝不覆盖用户改动。
          直连 GitHub 失败时自动改用 ghproxy.net / gh-proxy.com 拉取（v1.10.1）。
  #>
  param([Parameter(Mandatory = $true)][string]$Path, [string]$Target = '')
  if (-not (Test-Path (Join-Path $Path '.git'))) { throw "不是 git 目录：$Path" }
  if (Test-GitDirty -Path $Path) {
    throw "$Path 有未提交改动，拒绝自动更新。请先提交/还原，或手动处理后再试。"
  }
  $origin = (& git -C $Path remote get-url origin 2>$null)
  if ($origin) { $origin = "$origin".Trim() } else { $origin = '' }
  if (-not $origin) { throw "无法读取 git 远端：$Path" }
  $doneUrl = ''
  foreach ($u in (Get-GitUrlCandidates -Url $origin)) {
    # 显式 refspec：即使走镜像 URL（不是已命名 remote）也把全部分支和 tag 拉进本地对象库，
    # 这样任意锁定 commit 都能 checkout（只 fetch HEAD 的话，旧 commit 可能拿不到）。
    & git -C $Path fetch $u '+refs/heads/*:refs/remotes/origin/*' '+refs/tags/*:refs/tags/*' --prune 2>$null
    if ($LASTEXITCODE -eq 0) { $doneUrl = $u; break }
    Write-Note "git fetch 失败：$u"
  }
  if (-not $doneUrl) { throw "git fetch 失败：$Path（直连 GitHub 与 ghproxy 镜像都不可用，请检查网络/代理）" }
  if ($doneUrl -ne $origin) { Write-Detail "已通过镜像拉取：$doneUrl" }
  if (-not $Target) {
    $line = & git -C $Path ls-remote $doneUrl HEAD 2>$null
    if ($LASTEXITCODE -eq 0 -and $line) { $Target = ("$line".Split("`t")[0]).Trim() }
  }
  if (-not $Target) { throw "无法确定 $Path 要更新到哪个版本" }
  & git -C $Path checkout --detach $Target 2>$null
  if ($LASTEXITCODE -ne 0) { throw "git checkout $Target 失败：$Path" }
  Write-Done "$(Split-Path $Path -Leaf) 已更新到 $($Target.Substring(0, 7))"
}

function Get-HfRevision {
  <# 作用：问 HuggingFace 仓库 main 的 revision（commit sha）。失败返回 ''。 #>
  param([Parameter(Mandatory = $true)][string]$Repo, [string[]]$ProxyArgs)
  $api = "$HF_ENDPOINT/api/models/$Repo"
  $raw = & curl.exe -sL @ProxyArgs --max-time 60 $api 2>$null
  if ($LASTEXITCODE -ne 0 -or -not $raw) { return '' }
  try { $sha = "$(($raw | ConvertFrom-Json).sha)" } catch { return '' }
  if ($sha -match '^[0-9a-fA-F]{40}$') { return $sha }
  return ''
}

function Resolve-HfRevision {
  <#
    作用：决定 HF 下载用哪个 revision。
          -Latest=false：用 versions.json 的已验证 revision（没有才查 main）；
          -Latest=true ：查 main 的最新 sha；查不到就退回已验证值。
  #>
  param([Parameter(Mandatory = $true)][string]$Repo, [switch]$Latest)
  $pin = Get-VersionPin -Section 'hf' -Name $Repo
  if (-not $Latest -and $pin) { return $pin }
  $proxyArgs = @()
  $proxy = Get-HfProxy
  if ($proxy) { $proxyArgs = @('--proxy', $proxy) }
  $rev = Get-HfRevision -Repo $Repo -ProxyArgs $proxyArgs
  if ($rev) { return $rev }
  if ($pin) {
    Write-Note "查不到 $Repo 的远端 revision，退回已验证版本 $($pin.Substring(0, 7))"
    return $pin
  }
  throw "查不到 $Repo 的远端 revision，versions.json 里也没有记录；请检查网络或先手工填写"
}

function Assert-ComfyStopped {
  <# 卸载 / 覆盖节点前先确认 ComfyUI 没在跑：运行中删目录会因文件占用半途失败。 #>
  if (Test-ComfyApi) {
    throw "ComfyUI 正在运行（$COMFY_URL）。请先停止服务再卸载，避免删到一半失败。"
  }
}

function Remove-ProjectPath {
  <#
    作用：卸载时删目录。拒绝可疑短路径；默认要求输入 DELETE 二次确认。
  #>
  param(
    [Parameter(Mandatory = $true)][string]$Path,
    [string]$Label = '',
    [switch]$Yes
  )
  if (-not $Path -or $Path.TrimEnd('\').Length -lt 4) { throw "拒绝删除可疑路径：$Path" }
  $name = if ($Label) { $Label } else { Split-Path $Path -Leaf }
  if (-not (Test-Path $Path)) {
    Write-Done "$name 本来就不存在：$Path"
    return
  }
  if (-not $Yes) {
    Write-Note "即将删除 $name ：$Path"
    $ans = Read-Host '确认请输入 DELETE（其它任意输入取消）'
    if ($ans -ne 'DELETE') { Write-Note '已取消卸载'; return }
  }
  try {
    Remove-Item -Path $Path -Recurse -Force -ErrorAction Stop
    Write-Done "已删除：$Path"
  } catch {
    throw "删除失败（可能有进程占用）：$Path`n$($_.Exception.Message)"
  }
}

function Write-Step   { param([int]$Index,[int]$Total,[string]$Text)
  Write-Host ""
  Write-Host ("[{0}/{1}] {2}" -f $Index, $Total, $Text) -ForegroundColor Cyan }
function Write-Done   { param([string]$Text) Write-Host "  [完成] $Text" -ForegroundColor Green }
function Write-Note   { param([string]$Text) Write-Host "  [注意] $Text" -ForegroundColor Yellow }
function Write-Detail { param([string]$Text) Write-Host "         $Text" -ForegroundColor DarkGray }

function Test-Cmd { param([string]$Name) return [bool](Get-Command $Name -ErrorAction SilentlyContinue) }

function Test-FfmpegCapable {
  <#
    作用：判断这个 ffmpeg 能不能干我们的活。
          默认要能读 rawvideo（SeedVR2 的 ffmpeg 编码后端靠管道喂原始帧，
          没有这个 demuxer 就会 `Unknown input format: 'rawvideo'`）；
          加 -NeedX265 时还要求带 libx265（--10bit 输出用）。
  #>
  param([Parameter(Mandatory = $true)][string]$Exe, [switch]$NeedX265)
  if (-not (Test-Path $Exe)) { return $false }
  $dem = & $Exe -hide_banner -demuxers 2>$null
  if (-not ($dem | Select-String -Pattern '\brawvideo\b' -Quiet)) { return $false }
  if ($NeedX265) {
    $enc = & $Exe -hide_banner -encoders 2>$null
    if (-not ($enc | Select-String -Pattern 'libx265' -Quiet)) { return $false }
  }
  return $true
}

function Resolve-FfmpegTool {
  <#
    作用：找一个「能干活的」ffmpeg，返回绝对路径；找不到返回 $null。
    顺序：环境变量 FFMPEG_PATH > PATH 上的 ffmpeg（能力探测通过才用）> $FFMPEG_CANDIDATES。
    结果会缓存，避免每次调用都跑一遍探测。
  #>
  param([switch]$NeedX265)
  $key = if ($NeedX265) { 'x265' } else { 'basic' }
  if ($Global:FFMPEG_RESOLVED -and $Global:FFMPEG_RESOLVED.ContainsKey($key)) {
    return $Global:FFMPEG_RESOLVED[$key]
  }
  if (-not $Global:FFMPEG_RESOLVED) { $Global:FFMPEG_RESOLVED = @{} }

  $hit = $null
  if ($env:FFMPEG_PATH) {
    if (Test-FfmpegCapable -Exe $env:FFMPEG_PATH -NeedX265:$NeedX265) {
      $hit = $env:FFMPEG_PATH
    } else {
      Write-Note "FFMPEG_PATH 指向的 ffmpeg 不满足要求，继续往下找：$env:FFMPEG_PATH"
    }
  }
  if (-not $hit) {
    $onPath = (Get-Command ffmpeg -ErrorAction SilentlyContinue).Source
    if ($onPath -and (Test-FfmpegCapable -Exe $onPath -NeedX265:$NeedX265)) { $hit = $onPath }
  }
  if (-not $hit) {
    foreach ($pat in $FFMPEG_CANDIDATES) {
      foreach ($c in @(Get-ChildItem -Path $pat -File -ErrorAction SilentlyContinue | Sort-Object FullName -Descending)) {
        if (Test-FfmpegCapable -Exe $c.FullName -NeedX265:$NeedX265) { $hit = $c.FullName; break }
      }
      if ($hit) { break }
    }
  }
  $Global:FFMPEG_RESOLVED[$key] = $hit
  return $hit
}

function Enable-FfmpegOnPath {
  <#
    作用：把「能用的」ffmpeg 所在目录插到当前进程 PATH 的最前面，返回该 exe 的绝对路径。
          找不到可用的就返回 $null。

    为什么必须动 PATH：
      SeedVR2 的 inference_cli.py 里写死了裸命令 —— 校验用 `shutil.which("ffmpeg")`，
      编码用 `subprocess.Popen(['ffmpeg', ...])`。所以就算我们在 PowerShell 里探测出
      完整版路径也没用，子进程照样按 PATH 顺序拿到第一个 ffmpeg。
      本机实测 PATH 第一个是 TRAE 自带的精简构建（--disable-everything，无 rawvideo、
      无 libx265），CLI 走到 ffmpeg 后端会 `Unknown input format: 'rawvideo'` 直接崩。
      把完整版目录提到最前面，子进程才会用对的那个。

    注意：只影响当前 PowerShell 进程及其子进程，不改系统环境变量。
  #>
  param([switch]$NeedX265)
  $exe = Resolve-FfmpegTool -NeedX265:$NeedX265
  if (-not $exe) { return $null }
  $dir = Split-Path $exe -Parent
  $rest = @($env:PATH -split ';' | Where-Object { $_ -and ($_.TrimEnd('\') -ne $dir.TrimEnd('\')) })
  $env:PATH = $dir + ';' + ($rest -join ';')
  return $exe
}

function New-ProjectDirs {
  foreach ($d in @($UPSCALE_ROOT, $UPSCALE_IO, $INPUT_DIR, $OUTPUT_DIR)) {
    if (-not (Test-Path $d)) { New-Item -ItemType Directory -Path $d -Force | Out-Null }
  }
}

function Show-Gpu {
  if (-not (Test-Cmd 'nvidia-smi')) { Write-Note '未找到 nvidia-smi，跳过显卡检查'; return }
  Write-Host "  当前显卡：" -ForegroundColor Gray
  $rows = & nvidia-smi --query-gpu=index,name,memory.total,driver_version --format=csv,noheader 2>$null
  foreach ($r in $rows) { Write-Host "    $r" -ForegroundColor Gray }
}

function Get-GpuTotalVramMB {
  <#
    作用：读 NVIDIA 显卡的总显存（MB），多卡取最大值；拿不到返回 0。
    多卡取最大而不是相加：单张卡跑单个模型，能放下的是最大那张卡。
  #>
  if (-not (Test-Cmd 'nvidia-smi')) { return 0 }
  $rows = & nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits 2>$null
  if ($LASTEXITCODE -ne 0) { return 0 }
  $vals = @()
  foreach ($r in $rows) {
    $v = "$r".Trim()
    if ($v -match '^\d+$') { $vals += [int]$v }
  }
  if ($vals.Count -eq 0) { return 0 }
  return ($vals | Measure-Object -Maximum).Maximum
}

function Resolve-SeedVr2Profile {
  <#
    作用：把 -Profile auto 解析成 12g / 16g / 24g；显式档位原样返回。
    阈值按「能放下的最大档」从严取：
      <= 13 GB  -> 12g（8~12G 卡都走 3B FP8 + BlockSwap）
      <  22 GB  -> 16g（16G 卡走 3B FP16，20G 卡也留余量）
      >= 22 GB  -> 24g（24G 卡才上 7B）
    探测不到显存时直接报错，**不再默认 24g** —— 小显存机器套 24g 只会在
    跑到一半时 OOM，浪费几小时。
  #>
  param([string]$Profile)
  if ($Profile -and $Profile -ne 'auto') { return $Profile }
  $mb = Get-GpuTotalVramMB
  if ($mb -le 0) {
    throw "无法读取 NVIDIA 显存（nvidia-smi 不可用或没有 NVIDIA 显卡），不能自动选档。`n  请显式指定：-Profile 12g / 16g / 24g / custom"
  }
  if ($mb -le 13 * 1024) { return '12g' }
  if ($mb -lt 22 * 1024) { return '16g' }
  return '24g'
}

function Get-BasePython {
  # 找一个 3.12 / 3.13 解释器，用作 ComfyUI 虚拟环境的基础
  $uvRoot = Join-Path $env:APPDATA 'uv\python'
  if (Test-Path $uvRoot) {
    foreach ($pat in @('cpython-3.13*', 'cpython-3.12*')) {
      $hit = Get-ChildItem $uvRoot -Directory -Filter $pat -ErrorAction SilentlyContinue |
             Sort-Object Name -Descending | Select-Object -First 1
      if ($hit) {
        $exe = Join-Path $hit.FullName 'python.exe'
        if (Test-Path $exe) { return $exe }
      }
    }
  }
  foreach ($p in @(
      (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'),
      (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'),
      'C:\Python313\python.exe',
      'C:\Python312\python.exe')) {
    if (Test-Path $p) { return $p }
  }
  if (Test-Cmd 'py') {
    foreach ($v in @('-3.13', '-3.12')) {
      $exe = & py $v -c "import sys;print(sys.executable)" 2>$null
      if ($LASTEXITCODE -eq 0 -and $exe) { return $exe.Trim() }
    }
  }
  return $null
}

function Assert-ComfyReady {
  if (-not (Test-Path $COMFY_PY)) {
    throw "未找到 ComfyUI 虚拟环境：$COMFY_PY`n请先运行 00-ComfyUI底座\安装ComfyUI.ps1"
  }
}

function Get-VideoFiles {
  param([string]$Path)
  if (Test-Path -Path $Path -PathType Leaf) { return @(Get-Item $Path) }
  if (Test-Path -Path $Path -PathType Container) {
    return @(Get-ChildItem $Path -File |
             Where-Object { $_.Extension -match '^\.(mp4|mkv|mov|avi|webm|flv|ts|m4v|wmv)$' })
  }
  throw "输入路径不存在：$Path"
}

# ================= ComfyUI 自定义节点安装 =================

function Install-ComfyNode {
  <#
    作用：把某个 ComfyUI 自定义节点仓库克隆到 custom_nodes，并装好它的 Python 依赖。
    参数 RepoUrl 形如 https://github.com/作者/仓库.git；DirName 是落在 custom_nodes 下的目录名。
    默认克隆后切到 versions.json 里的已验证 commit；-Latest 才追远端 HEAD，
    并且只更新工作区干净的已有目录（有本地改动会拒绝，避免覆盖用户修改）。
  #>
  param(
    [Parameter(Mandatory = $true)][string]$RepoUrl,
    [Parameter(Mandatory = $true)][string]$DirName,
    [string]$Commit = '',
    [switch]$Latest,
    [switch]$SkipRequirements   # 节点 requirements 不能直接 pip -r（如含 ".[convrot]"）时由调用方自己装依赖
  )
  Assert-ComfyReady
  $target = Join-Path $COMFY_NODES $DirName
  if (Test-Path $target) {
    if ($Latest) {
      Update-GitRepo -Path $target
    } else {
      $have = Get-GitDescribe -Path $target
      $want = if ($Commit) { $Commit.Substring(0, 7) } else { '最新' }
      Write-Done "$DirName 已存在（$have，锁 $want），保留当前版本；加 -Latest 可更新"
    }
  } else {
    $cloned = $false
    foreach ($u in (Get-GitUrlCandidates -Url $RepoUrl)) {
      if (Test-Path $target) { Remove-Item $target -Recurse -Force -ErrorAction SilentlyContinue }
      & git clone $u $target
      if ($LASTEXITCODE -eq 0) { $cloned = $true; break }
      Write-Note "克隆失败：$u"
    }
    if (-not $cloned) { throw "克隆 $RepoUrl 失败（直连与 ghproxy 镜像都不可用），请检查网络/代理" }
    Write-Detail "已克隆来源：$u"
    # 即使本次走镜像克隆，origin 也固定回 GitHub 规范地址；以后 fetch 仍由 Update-GitRepo 自动回退镜像。
    & git -C $target remote set-url origin $RepoUrl 2>$null
    if ($Commit -and -not $Latest) {
      & git -C $target checkout --detach $Commit 2>$null
      if ($LASTEXITCODE -ne 0) { throw "$DirName 切换到锁定版本 $Commit 失败" }
      Write-Done "已克隆并锁定 $DirName @ $($Commit.Substring(0, 7))"
    } else {
      Write-Done "已克隆 $DirName（最新版）"
    }
  }
  if ($SkipRequirements) {
    Write-Detail "$DirName 源码已就位（依赖由调用脚本安装）"
    return
  }
  $req = Join-Path $target 'requirements.txt'
  if (Test-Path $req) {
    # 带 -c 约束，防止节点 requirements 把已验证的 PyTorch 栈换掉。
    $pipArgs = @('-r', $req)
    $torchConstraints = Join-Path $COMFY_DIR 'constraints-torch.txt'
    if (Test-Path $torchConstraints) { $pipArgs += @('-c', $torchConstraints) }
    & $COMFY_PY -m pip install @pipArgs
    if ($LASTEXITCODE -ne 0) { throw "$DirName 依赖安装失败" }
    Write-Done "$DirName 依赖已安装"
  } else {
    Write-Note "$DirName 没有 requirements.txt，跳过依赖安装"
  }
}

# ================= HuggingFace 模型下载 =================

function Get-HfProxy {
  <#
    作用：决定下载模型时用哪个 HTTP 代理。
    背景：实测 hf-mirror.com 直连只有 0.04 MB/s（同一时刻走本机代理 3.03 MB/s，差 75 倍），
          且直连时 huggingface_hub 会因 10 秒读超时抛 `ReadError ... _ssl.c:2580`，
          表现为「.incomplete 文件一直是 0 字节」的假死。
    优先级：环境变量 HF_PROXY > 自动探测本机常见代理端口 > 直连。
          设 HF_PROXY=none 可强制直连。
  #>
  if ($env:HF_PROXY) {
    if ($env:HF_PROXY -in @('none', 'off', 'direct')) { return '' }
    return $env:HF_PROXY
  }
  foreach ($port in @(7890, 7891, 10809, 1080)) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
      $iar = $client.BeginConnect('127.0.0.1', $port, $null, $null)
      if ($iar.AsyncWaitHandle.WaitOne(300) -and $client.Connected) { return "http://127.0.0.1:$port" }
    } catch {
    } finally { $client.Close() }
  }
  return ''
}

function Get-RemoteSize {
  <#
    作用：问出远端文件的真实字节数，用于下载完整性校验。
    先 HEAD（快），但 hf-mirror 对非 LFS 小文件偶尔回 `Content-Length: 0`，
    拿不到可信值时再用 1 字节 Range GET，从 `Content-Range: bytes 0-0/总长` 里读总长。
  #>
  param([string]$Url, [string[]]$ProxyArgs)
  $head = & curl.exe -sIL @ProxyArgs --max-time 60 $Url 2>$null
  $cl = ($head | Select-String -Pattern '^content-length:' | Select-Object -Last 1) -replace '.*?:\s*', ''
  if ($cl -match '^\d+$' -and [long]$cl -gt 0) { return [long]$cl }

  $dump = & curl.exe -sL @ProxyArgs --max-time 60 -r 0-0 -D - -o NUL $Url 2>$null
  $cr = ($dump | Select-String -Pattern '^content-range:' | Select-Object -Last 1) -replace '.*?:\s*', ''
  if ($cr -match '/(\d+)$') { return [long]$Matches[1] }
  return 0
}

function Invoke-HfDownload {
  <#
    作用：把 HuggingFace 仓库的文件拉到指定目录，断点续传 + 失败自动重试。
          Include 传逗号分隔的文件名（例如 "a.safetensors,b.safetensors"），
          默认 '*' 表示整仓全部文件（走 /api/models 拿清单）。
          已存在且大小正确的文件会跳过，所以重跑不会重下。

    为什么不用 huggingface_hub 的 snapshot_download：
      2026-09-24 实测，hf-mirror.com 直连只有 0.04 MB/s，10 秒读超时会抛
      `ReadError ... _ssl.c:2580`，表现为 .incomplete 文件长期停在 0 字节的假死
      （换成走本机代理也一样卡死，与网络无关，是该库自身的问题）。
      同一时刻 curl.exe 走本机代理稳定 3.07 MB/s（3 分钟 553 MB 不掉速），
      且 curl 自带 `-C -` 续传。所以下载统一走 curl.exe。

    注意：PowerShell 5.1 里 `curl` 是 Invoke-WebRequest 的别名，必须写全 `curl.exe`。
  #>
  param(
    [Parameter(Mandatory = $true)][string]$Repo,
    [Parameter(Mandatory = $true)][string]$LocalDir,
    [string]$Include = '*',
    [string]$Revision = 'main'      # 锁定的 commit sha 或分支；versions.json 的 hf 分区给出
  )
  if (-not (Test-Cmd 'curl.exe')) { throw '找不到 curl.exe（Windows 10 1803+ 自带），无法下载模型' }
  New-Item -ItemType Directory -Path $LocalDir -Force | Out-Null

  $proxy = Get-HfProxy
  $proxyArgs = @()
  if ($proxy) { $proxyArgs = @('--proxy', $proxy) }
  Write-Detail "仓库 $Repo  ->  $LocalDir"
  Write-Detail "revision：$Revision"
  Write-Detail "下载源：$HF_ENDPOINT"
  Write-Detail "代理：$(if ($proxy) { $proxy } else { '直连（如需代理请设 HF_PROXY=http://127.0.0.1:端口）' })"

  # ---------- 1. 确定要下哪些文件（顺手取 LFS 文件的 sha256） ----------
  # HF API 的 siblings 里，LFS 文件带 lfs.sha256（镜像同样提供）。拿不到就只校验大小，
  # 不因为一次 API 失败阻断下载。
  $files = @()
  $shaMap = @{}
  $api = if ($Revision -and $Revision -ne 'main') {
    "$HF_ENDPOINT/api/models/$Repo/revision/$Revision"
  } else {
    "$HF_ENDPOINT/api/models/$Repo"
  }
  $raw = & curl.exe -sL @proxyArgs --max-time 60 $api 2>$null
  if ($LASTEXITCODE -eq 0 -and $raw) {
    try {
      $siblings = @(($raw | ConvertFrom-Json).siblings)
      foreach ($s in $siblings) {
        $rf = "$($s.rfilename)"
        if (-not $rf) { continue }
        $h = if ($s.lfs) { "$($s.lfs.sha256)" } else { '' }
        if ($h -notmatch '^[0-9a-fA-F]{64}$') {
          $h = if ($s.lfs -and "$($s.lfs.oid)" -match '^[0-9a-fA-F]{64}$') { "$($s.lfs.oid)" } else { '' }
        }
        if ($h) { $shaMap[$rf] = $h }
      }
      if ($Include -eq '*') {
        $files = @($siblings | ForEach-Object { "$($_.rfilename)" } |
                   Where-Object { $_ -and $_ -ne '.gitattributes' })
      }
    } catch {
      if ($Include -eq '*') { throw "解析 $Repo 的文件清单失败（$api）" }
    }
  } elseif ($Include -eq '*') {
    throw "拉取 $Repo 的文件清单失败（$api）"
  }
  if ($Include -ne '*') {
    $files = @($Include -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ })
  }
  if ($files.Count -eq 0) { throw "仓库 $Repo 没解析出任何待下载文件（Include=$Include）" }

  # ---------- 2. 逐个文件下载 ----------
  foreach ($f in $files) {
    $url = "$HF_ENDPOINT/$Repo/resolve/$Revision/$f"
    $target = Join-Path $LocalDir $f
    $parent = Split-Path $target -Parent
    if (-not (Test-Path $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }

    $expect = Get-RemoteSize -Url $url -ProxyArgs $proxyArgs
    $have = if (Test-Path $target) { (Get-Item $target).Length } else { 0 }
    $wantHash = "$($shaMap[$f])"

    # 比远端还大 = 续传拼坏的残件，curl -C - 修不了，删掉重下。
    if ($expect -gt 0 -and $have -gt $expect) {
      Write-Note "已有文件比远端大，删除重下：$f"
      Remove-Item $target -Force -ErrorAction SilentlyContinue
      $have = 0
    }

    if ($expect -gt 0 -and $have -eq $expect) {
      if (-not $wantHash -or (Get-FileHash $target -Algorithm SHA256).Hash -eq $wantHash.ToUpperInvariant()) {
        Write-Detail "已完整，跳过：$f（$([math]::Round($expect / 1MB, 1)) MB）"
        continue
      }
      Write-Note "大小对但 SHA256 不符，删除重下：$f"
      Remove-Item $target -Force -ErrorAction SilentlyContinue
    }
    Write-Detail "开始下载：$f（约 $([math]::Round($expect / 1MB, 1)) MB）"

    # 单文件最多重试 5 轮，每轮 curl 自己还会重试 5 次；续传从已有字节接着写
    $ok = $false
    for ($i = 1; $i -le 5; $i++) {
      $curlArgs = @('-L', '--fail', '--progress-bar', '-C', '-', '-o', $target,
                    '--retry', '5', '--retry-delay', '3', '--retry-all-errors',
                    '--max-time', '7200') + $proxyArgs + @($url)
      $sw = [Diagnostics.Stopwatch]::StartNew()
      & curl.exe @curlArgs
      $code = $LASTEXITCODE
      $sw.Stop()

      $got = if (Test-Path $target) { (Get-Item $target).Length } else { 0 }
      if ($expect -gt 0 -and $got -eq $expect) {
        if ($wantHash) {
          $gotHash = (Get-FileHash $target -Algorithm SHA256).Hash
          if ($gotHash -ne $wantHash.ToUpperInvariant()) {
            Write-Note ("SHA256 不符（{0}… ≠ {1}…），删除重下：{2}" -f `
              $gotHash.Substring(0, 12), $wantHash.Substring(0, 12), $f)
            Remove-Item $target -Force -ErrorAction SilentlyContinue
            continue
          }
        }
        $ok = $true
        Write-Done ("{0} 下载完成，{1} MB，用时 {2:hh\:mm\:ss}" -f $f, [math]::Round($got / 1MB, 1), $sw.Elapsed)
        break
      }
      if ($expect -eq 0 -and $code -eq 0) {
        if ($got -le 0) {
          Write-Note "下载结果为空文件，按失败处理：$f"
          Remove-Item $target -Force -ErrorAction SilentlyContinue
          continue
        }
        if ($wantHash -and (Get-FileHash $target -Algorithm SHA256).Hash -ne $wantHash.ToUpperInvariant()) {
          Write-Note "SHA256 不符，删除重下：$f"
          Remove-Item $target -Force -ErrorAction SilentlyContinue
          continue
        }
        $ok = $true
        $how = if ($wantHash) { '已按 SHA256 校验' } else { '无远端大小与哈希，无法校验' }
        Write-Done "$f 下载完成（$how，$([math]::Round($got / 1MB, 1)) MB）"
        break
      }
      Write-Note ("「{0}」中断（已下 {1} MB，curl 退出码 {2}），第 {3}/5 轮重试" -f `
        $f, [math]::Round($got / 1MB, 1), $code, $i)
      Start-Sleep -Seconds 3
    }
    if (-not $ok) {
      throw "下载 $Repo/$f 失败（源：$HF_ENDPOINT，代理：$(if ($proxy) { $proxy } else { '直连' })）"
    }
  }
}

function Assert-ModelFiles {
  <#
    作用：校验模型目录里该有的关键文件都在。缺文件时直接报错，
          避免等到 ComfyUI 里跑一半才发现模型不全。
  #>
  param(
    [Parameter(Mandatory = $true)][string]$Dir,
    [Parameter(Mandatory = $true)][string[]]$Files
  )
  $missing = @()
  foreach ($f in $Files) {
    if (-not (Test-Path (Join-Path $Dir $f))) { $missing += $f }
  }
  if ($missing.Count -gt 0) {
    throw "模型目录 $Dir 缺少文件：`n  - " + ($missing -join "`n  - ")
  }
  $size = [math]::Round(((Get-ChildItem $Dir -File | Measure-Object Length -Sum).Sum / 1GB), 2)
  Write-Done "模型校验通过（$($Files.Count) 个关键文件，合计 $size GB）"
}

# ================= 音轨回接（SeedVR2 专用） =================

function Get-FFmpegExe {
  <#
    作用：拿一个能用的 ffmpeg 绝对路径。
          优先完整版（Resolve-FfmpegTool）；音轨回接只需要流拷贝，
          所以完整版找不到时退回 PATH 上的 ffmpeg——精简版也能干这活。
  #>
  $full = Resolve-FfmpegTool
  if ($full) { return $full }
  return (Get-Command ffmpeg -ErrorAction SilentlyContinue).Source
}

function Get-FfprobeExe {
  <# 作用：拿 ffprobe 的绝对路径，优先用完整版 ffmpeg 的同目录兄弟。 #>
  $full = Resolve-FfmpegTool
  if ($full) {
    $sibling = Join-Path (Split-Path $full -Parent) 'ffprobe.exe'
    if (Test-Path $sibling) { return $sibling }
  }
  return (Get-Command ffprobe -ErrorAction SilentlyContinue).Source
}

function Test-HasAudio {
  <#
    作用：判断视频里有没有音轨，**三态**返回：
            $true  = 有音轨
            $false = 确认没有音轨
            $null  = 判断不了（缺 ffprobe / 文件损坏 / ffprobe 退出码非 0）

    为什么不能只有两态：以前探测失败也返回 $false，调用方会当成"没有音轨"，
    于是带声音的素材被静默丢掉原声；反过来一律当"有"又会让无音轨素材在
    VHS 节点直接报错。判断不了时必须让调用方要求用户显式二选一。
  #>
  param([Parameter(Mandatory = $true)][string]$Path)
  $probe = Get-FfprobeExe
  if (-not $probe) { return $null }
  $s = & $probe -v error -select_streams a -show_entries stream=index -of csv=p=0 $Path 2>$null
  if ($LASTEXITCODE -ne 0) { return $null }
  return [bool]($s | Where-Object { $_ -match '^\d+' })
}

function Restore-AudioTrack {
  <#
    作用：把源视频的音轨原样搬到放大后的输出上（视频流 -c:v copy，不重编码）。
    背景：SeedVR2 的 inference_cli.py 只处理画面，没有任何音频相关参数，
          实测 720p 带 AAC 的素材放大后音轨整条丢失，所以必须自己用 ffmpeg 补回来。
    返回：$true 表示成功接上，$false 表示源没音轨或工具缺失（都不是错误）。
  #>
  param(
    [Parameter(Mandatory = $true)][string]$Source,
    [Parameter(Mandatory = $true)][string]$Target
  )
  $exe = Get-FFmpegExe
  if (-not $exe) { Write-Note "没找到 ffmpeg，跳过音轨回接：$(Split-Path $Target -Leaf)"; return $false }
  $hasAudio = Test-HasAudio -Path $Source
  if ($hasAudio -eq $false) { return $false }
  if ($null -eq $hasAudio) {
    Write-Note "无法判断源是否有音轨，跳过音轨回接：$(Split-Path $Target -Leaf)"
    return $false
  }

  $tmp = "$Target.audio.mp4"
  & $exe -y -loglevel error -i $Target -i $Source -map 0:v:0 -map 1:a:0 -c:v copy -c:a copy $tmp 2>$null
  if ($LASTEXITCODE -ne 0 -or -not (Test-Path $tmp)) {
    Write-Note "音轨回接失败：$(Split-Path $Target -Leaf)"
    Remove-Item $tmp -Force -ErrorAction SilentlyContinue
    return $false
  }
  Move-Item -Path $tmp -Destination $Target -Force
  Write-Detail "已回接音轨：$(Split-Path $Target -Leaf)"
  return $true
}

# ================= ComfyUI HTTP API（方案二批量放大用） =================

function Test-ComfyApi {
  <# 作用：探测 ComfyUI 服务是否已经在跑。跑着才走 API，否则只能提示用户先启动。 #>
  param([string]$Url = $COMFY_URL)
  try {
    Invoke-RestMethod -Uri "$Url/system_stats" -TimeoutSec 5 -UseBasicParsing | Out-Null
    return $true
  } catch { return $false }
}

function Wait-ComfyApi {
  param([string]$Url = $COMFY_URL, [int]$TimeoutSec = 300)
  $sw = [Diagnostics.Stopwatch]::StartNew()
  while ($sw.Elapsed.TotalSeconds -lt $TimeoutSec) {
    if (Test-ComfyApi -Url $Url) { return $true }
    Start-Sleep -Seconds 3
  }
  return $false
}

function Invoke-ComfyPrompt {
  <#
    作用：把一个 API 格式的工作流提交给 ComfyUI 执行，并等它跑完。
          API 格式 = { "节点ID": { "class_type": "节点名", "inputs": {...} } }
          比在网页上点按钮更适合批量：可以脚本里循环几百个视频。
    返回：该次执行的 prompt_id
  #>
  param(
    [Parameter(Mandatory = $true)][hashtable]$Prompt,
    [string]$Url = $COMFY_URL,
    [int]$TimeoutSec = 7200
  )
  $payload = @{ prompt = $Prompt; client_id = [guid]::NewGuid().ToString() } | ConvertTo-Json -Depth 30 -Compress
  $resp = Invoke-RestMethod -Uri "$Url/prompt" -Method Post -Body $payload `
                            -ContentType 'application/json' -TimeoutSec 60
  if ($resp.node_errors -and $resp.node_errors.PSObject.Properties.Count -gt 0) {
    throw ("工作流被拒绝，节点报错：" + ($resp.node_errors | ConvertTo-Json -Depth 10 -Compress))
  }
  $pid_ = $resp.prompt_id
  if (-not $pid_) { throw "提交失败，服务端未返回 prompt_id" }

  $sw = [Diagnostics.Stopwatch]::StartNew()
  while ($sw.Elapsed.TotalSeconds -lt $TimeoutSec) {
    Start-Sleep -Seconds 3
    $hist = Invoke-RestMethod -Uri "$Url/history/$pid_" -TimeoutSec 30
    $entry = $hist.$pid_
    if ($entry) {
      $status = $entry.status.status_str
      if ($status -eq 'error') {
        $msg = ($entry.status.messages | ConvertTo-Json -Depth 10 -Compress)
        throw "ComfyUI 执行出错：$msg"
      }
      if ($status -eq 'success') { return $pid_ }
    }
    Write-Host "." -NoNewline -ForegroundColor DarkGray
  }
  throw "等待超时（$TimeoutSec 秒），任务可能还在跑，可到网页界面查看队列"
}

function Invoke-GhAsset {
  <#
    作用：从 GitHub release 资产地址下载文件；直连不通就自动切国内镜像。
    参数：-Url 资产地址；-OutFile 目标文件；-ExpectSize 期望字节数（0 = 不校验）；
          -Sha256 期望的 SHA256（空 = 不校验；GitHub release API 的 digest 字段可直接用）；
          -Proxy 代理（空 = 自动探测，'none' = 直连）。
    返回：$true 下载并通过「精确大小 +（可选）SHA256」校验 / $false 全部地址都失败。
    注意：大小必须**精确相等**。以前用 `>=`，续传出超长残件时会被当成"已完成"，
          后面解压/使用才炸，排查成本极高。
    依据：handoff §2.3 —— ghproxy.net / gh-proxy.com 对 release 资产有效；
          curl.exe 从 Win10 1803 起内置，`-C -` 可续传（同一文件换镜像也能接上）。
  #>
  param([string]$Url, [string]$OutFile, [long]$ExpectSize = 0, [string]$Proxy = '', [string]$Sha256 = '')
  if (-not $Proxy) { $Proxy = Get-HfProxy }
  $curl = Join-Path $env:SystemRoot 'System32\curl.exe'
  if (-not (Test-Path $curl)) { $curl = 'curl.exe' }
  # 已有文件比期望大 = 之前续传拼坏的残件，curl -C - 修不了，先删掉重下。
  if ((Test-Path $OutFile) -and $ExpectSize -gt 0 -and (Get-Item $OutFile).Length -gt $ExpectSize) {
    Remove-Item $OutFile -Force -ErrorAction SilentlyContinue
  }
  $cands = @($Url, "https://ghproxy.net/$Url", "https://gh-proxy.com/$Url")
  foreach ($u in $cands) {
    if ((Test-Path $OutFile) -and $ExpectSize -gt 0 -and (Get-Item $OutFile).Length -eq $ExpectSize) {
      if (-not $Sha256) { return $true }
      if ((Get-FileHash $OutFile -Algorithm SHA256).Hash -eq $Sha256.ToUpperInvariant()) { return $true }
      Remove-Item $OutFile -Force -ErrorAction SilentlyContinue   # 大小对但哈希不对：残件
    }
    $argList = @('-L', '--fail', '-C', '-', '--retry', '5', '--retry-delay', '3',
                 '--retry-all-errors', '--connect-timeout', '30', '-o', $OutFile)
    if ($Proxy -and $Proxy -ne 'none') { $argList += @('-x', $Proxy) }
    $argList += $u
    & $curl @argList
    if ($LASTEXITCODE -eq 0) {
      if ($ExpectSize -le 0 -and -not $Sha256) { return $true }
      if ($ExpectSize -gt 0) {
        $got = if (Test-Path $OutFile) { (Get-Item $OutFile).Length } else { 0 }
        if ($got -ne $ExpectSize) {
          Write-Note "大小不符（期望 $ExpectSize，实际 $got），换下一个地址：$u"
          continue
        }
      }
      if ($Sha256) {
        $gotHash = (Get-FileHash $OutFile -Algorithm SHA256).Hash
        if ($gotHash -ne $Sha256.ToUpperInvariant()) {
          Write-Note "SHA256 不符（$($gotHash.Substring(0, 12))… ≠ $($Sha256.Substring(0, 12))…），删除后换下一个地址：$u"
          Remove-Item $OutFile -Force -ErrorAction SilentlyContinue
          continue
        }
      }
      return $true
    }
    Write-Note "下载未完成（curl 退出码 $LASTEXITCODE），换下一个地址：$u"
  }
  return $false
}