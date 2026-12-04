<#
  03-SeedVR2\批量放大.ps1
  作用：调用 SeedVR2 节点自带的命令行 inference_cli.py 批量放大。
        它不像方案二那样需要 ComfyUI 服务在跑，直接起进程就行，最适合挂机跑通宵。

  -Profile 是「按显卡一键配好参数」，和 安装SeedVR2.ps1 的档位同名：
    12g  -> 4070 Super 12G     3B FP8 + BlockSwap 24 + VAE 分块
    16g  -> 4070 Ti Super 16G  3B FP16（画质优于 FP8）+ BlockSwap 16
    24g  -> 4090 24G           7B FP8(mixed) + torch.compile，画质优先
    custom -> 完全手动，用下面那些参数自己调

  下面的批大小/BlockSwap 是「起步值」，不是最优值：
  显存不够就减小 -BatchSize 或加大 -BlocksToSwap，显存有余就反向调。

  两个必须知道的点（脚本已自动处理，改脚本时别改回去）：
    * 编码后端默认 ffmpeg（x264 / H.264）。CLI 自己的默认是 opencv，
      会写成 MPEG-4 Part 2——二十年前的老编码，同画质下体积大得多。
    * SeedVR2 的 CLI 完全不处理音频，输出天然没有音轨。脚本跑完会用 ffmpeg
      把源音轨原样接回去（视频流 -c:v copy，不重编码）。

  示例：
    # 4070S 挂机跑一整个文件夹
    .\批量放大.ps1 -InputPath "E:\VideoUpscale\input" -Profile 12g

    # 4090 上冲画质，输出 1080 短边、10bit
    .\批量放大.ps1 -InputPath "a.mp4" -Profile 24g -Resolution 1080 -TenBit

    # 两张卡一起跑一个长视频（帧级并行）
    .\批量放大.ps1 -InputPath "a.mp4" -Profile 24g -CudaDevice "0,1" -ChunkSize 330

    # 显存不够时的手动兜底
    .\批量放大.ps1 -InputPath "a.mp4" -Profile custom `
                   -DitModel seedvr2_ema_3b-Q4_K_M.gguf -BlocksToSwap 32 -OffloadCpu -BatchSize 5 -TiledVae
#>

param(
  [Parameter(Mandatory = $true)][string]$InputPath,

  # 默认 auto：按 nvidia-smi 的总显存自动选 12g / 16g / 24g；
  # 探测不到显存会直接报错，要求显式指定（不再默认 24g）。
  [ValidateSet('auto', '12g', '16g', '24g', 'custom')][string]$Profile = 'auto',

  # ---- 以下参数留空则用 Profile 的推荐值 ----
  [string]$DitModel = '',
  [int]$Resolution = 0,            # 目标短边像素（不是放大倍数）
  [int]$MaxResolution = 0,         # 任一边上限，0=不限
  [int]$BatchSize = 0,             # 必须是 4n+1：1/5/9/13/17/21...
  [int]$BlocksToSwap = -1,         # -1=跟随 Profile；0=关闭；3B 上限 32，7B 上限 36
  [int]$ChunkSize = 0,             # >0 开启流式分块，长视频省内存
  [int]$TemporalOverlap = -1,
  [string]$CudaDevice = '',        # "0" 或 "0,1"
  [int]$Seed = 42,
  [ValidateSet('lab', 'wavelet', 'wavelet_adaptive', 'hsv', 'adain', 'none')]
  [string]$ColorCorrection = 'lab',

  # ---- 开关 ----
  [switch]$OffloadCpu,             # DiT/VAE 平时放内存，省显存（BlockSwap 的前置条件）
  [switch]$TiledVae,               # VAE 分块编解码
  [switch]$UniformBatchSize,       # 末批补齐，减少闪烁
  [switch]$CompileDit,             # torch.compile 加速 DiT（首次编译慢）
  [switch]$CompileVae,
  [switch]$CacheModels,            # 批量时模型常驻内存，避免反复加载（需 -OffloadCpu）
  [switch]$TenBit,                 # 需要 ffmpeg + libx265，10bit 输出减少色带

  # 视频编码后端。默认 ffmpeg（x264，H.264）；
  # 用 opencv 会写成 MPEG-4 Part 2（老编码，同画质下体积大得多），只在没 ffmpeg 时才用。
  [ValidateSet('ffmpeg', 'opencv')][string]$VideoBackend = 'ffmpeg',

  [string]$OutDir = '',
  [switch]$Overwrite
)

. "$PSScriptRoot\..\common.ps1"

# ---------- 1. 按显卡档次套用推荐参数 ----------
# 默认 auto：按 nvidia-smi 的总显存选档。以前默认 24g，12G/16G 的卡直接 OOM。
$Profile = Resolve-SeedVr2Profile -Profile $Profile
$rec = switch ($Profile) {
  '12g' { @{ Dit = 'seedvr2_ema_3b_fp8_e4m3fn.safetensors'; Res = 1080; Batch = 5;  Swap = 24; Offload = $true;  Tiled = $true;  Compile = $false } }
  '16g' { @{ Dit = 'seedvr2_ema_3b_fp16.safetensors';      Res = 1080; Batch = 9;  Swap = 16; Offload = $true;  Tiled = $true;  Compile = $false } }
  '24g' { @{ Dit = 'seedvr2_ema_7b_fp8_e4m3fn_mixed_block35_fp16.safetensors'; Res = 1080; Batch = 21; Swap = 0; Offload = $false; Tiled = $false; Compile = $true } }
  'custom' { @{ Dit = ''; Res = 1080; Batch = 5; Swap = 0; Offload = $false; Tiled = $false; Compile = $false } }
}

if (-not $DitModel)     { $DitModel = $rec.Dit }
if ($Resolution -le 0)  { $Resolution = $rec.Res }
if ($BatchSize -le 0)   { $BatchSize = $rec.Batch }
if ($BlocksToSwap -lt 0) { $BlocksToSwap = $rec.Swap }
if ($TemporalOverlap -lt 0) { $TemporalOverlap = if ($BatchSize -ge 17) { 3 } else { 0 } }

if (-not $OffloadCpu -and $rec.Offload) { $OffloadCpu = $true }
if (-not $TiledVae   -and $rec.Tiled)   { $TiledVae   = $true }
if (-not $CompileDit -and $rec.Compile) { $CompileDit = $true }

if (($BatchSize - 1) % 4 -ne 0) {
  throw "BatchSize 必须是 4n+1（1/5/9/13/17/21...），当前是 $BatchSize"
}
if ($BlocksToSwap -gt 0 -and -not $OffloadCpu) {
  throw 'BlockSwap 需要配合 -OffloadCpu（--dit_offload_device）才能生效'
}
if ($CacheModels -and -not $OffloadCpu) {
  throw '-CacheModels 需要配合 -OffloadCpu：--cache_dit 要求先指定 --dit_offload_device'
}
# 让 CLI 用上「能用的」ffmpeg：CLI 内部写死了裸命令 ffmpeg，只认 PATH，
# 所以这里把完整版目录提到 PATH 最前面（见 common.ps1 的 Enable-FfmpegOnPath）。
$FfmpegExe = $null
if ($VideoBackend -eq 'ffmpeg') {
  $FfmpegExe = Enable-FfmpegOnPath -NeedX265:$TenBit
  if (-not $FfmpegExe) {
    $why = if ($TenBit) { '带 libx265 的完整版 ffmpeg（--10bit 要用 x265）' } else { '支持 rawvideo 的完整版 ffmpeg' }
    throw "找不到$why。`n  可选做法：`n    1) 装一个完整版：winget install Gyan.FFmpeg（装完重开终端）`n    2) 或设环境变量 FFMPEG_PATH 指向 ffmpeg.exe`n    3) 或把 ffmpeg.exe 放到 $UPSCALE_ROOT\ffmpeg\bin\`n    4) 实在没有就加 -VideoBackend opencv（输出是老编码 MPEG-4，体积大，不推荐）"
  }

  # 注入之后必须用「真实子进程」复核一次，不能只看 Enable-FfmpegOnPath 的返回值。
  # 原因：CLI 是在 python 子进程里用 shutil.which('ffmpeg') 查的，而某些宿主（AI agent 的
  # 执行环境）会用固定快照重写子进程环境 —— 运行时改 $env:PATH 传不到子进程。
  # 那种情况下日志会打印出正确的 ffmpeg 路径、CLI 却报 requires ffmpeg in PATH，
  # 排查一次要花很久，所以在开跑前就拦住，并给出确定的解法。
  if (Test-Path $COMFY_PY) {
    $probe = & $COMFY_PY -c "import shutil;print(shutil.which('ffmpeg') or '')" 2>$null
    if (-not ("$probe".Trim())) {
      $msg = "探测到 ffmpeg（$FfmpegExe），但子进程 PATH 里拿不到它，SeedVR2 的 CLI 必然失败。`n" +
             "  原因：宿主进程改写了子进程环境，运行时注入 `$env:PATH 不生效。`n" +
             "  解决：把完整版 ffmpeg.exe + ffprobe.exe 放到 $UPSCALE_ROOT\ffmpeg\bin\，`n" +
             "        并把该目录写进【用户级】PATH（注册表级；改完必须开新终端）。`n" +
             "  应急：加 -VideoBackend opencv —— 输出 MPEG-4 Part 2，同画质体积大得多，不推荐。"
      throw $msg
    }
  }
}

# ---------- 2. 准备 ----------
$cli = Join-Path $COMFY_NODES 'seedvr2_videoupscaler\inference_cli.py'
if (-not (Test-Path $cli)) { throw "未安装 SeedVR2，请先运行 安装SeedVR2.ps1" }

$modelDir = Join-Path $COMFY_MODEL 'SEEDVR2'
if (-not (Test-Path $modelDir)) { throw "未找到权重目录 $modelDir，请先运行 安装SeedVR2.ps1" }
if ($DitModel -and -not (Test-Path (Join-Path $modelDir $DitModel))) {
  throw "缺少 DiT 权重 $DitModel`n请用对应档位重跑安装脚本，例如：  .\安装SeedVR2.ps1 -Profile $Profile"
}

if (-not $OutDir) { $OutDir = $OUTPUT_DIR }
if (-not (Test-Path $OutDir)) { New-Item -ItemType Directory -Path $OutDir -Force | Out-Null }

$isDir = Test-Path $InputPath -PathType Container
if (-not (Test-Path $InputPath)) { throw "输入路径不存在：$InputPath" }

# 安全闸：SeedVR2 的 CLI 收到 --output <目录> 时，输出名就是「输入名.mp4」，不会加后缀。
# 如果输出目录与输入目录相同，CLI 会先把源文件覆盖掉，脚本再改名也救不回来。
# 所以这里直接拒绝，宁可让用户换一个 -OutDir，也不冒丢源文件的风险。
$inFull  = (Get-Item $InputPath).FullName
$outFull = (Get-Item $OutDir).FullName
$inDir   = if ($isDir) { $inFull } else { Split-Path $inFull -Parent }
if ($inDir.TrimEnd('\') -ieq $outFull.TrimEnd('\')) {
  throw "输出目录不能与输入目录相同：$outFull`nSeedVR2 的 CLI 会先写出同名的「输入名.mp4」，再改名；同目录会覆盖源文件。请换一个 -OutDir。"
}

# ---------- 3. 拼命令行 ----------
# --model_dir 显式指定，免得 CLI 在 import folder_paths 失败时回退到 ./models/SEEDVR2
# 而受当前工作目录影响。
$a = @($cli, $InputPath, '--output', $OutDir, '--output_format', 'mp4',
       '--model_dir', $modelDir, '--resolution', $Resolution,
       '--batch_size', $BatchSize, '--seed', $Seed,
       '--color_correction', $ColorCorrection,
       '--temporal_overlap', $TemporalOverlap,
       '--video_backend', $VideoBackend)
if ($DitModel)             { $a += @('--dit_model', $DitModel) }
if ($MaxResolution -gt 0)  { $a += @('--max_resolution', $MaxResolution) }
if ($ChunkSize -gt 0)      { $a += @('--chunk_size', $ChunkSize) }
if ($CudaDevice)           { $a += @('--cuda_device', $CudaDevice) }
if ($UniformBatchSize)     { $a += '--uniform_batch_size' }
if ($TiledVae)             { $a += @('--vae_encode_tiled', '--vae_decode_tiled') }
if ($CompileDit)           { $a += '--compile_dit' }
if ($CompileVae)           { $a += '--compile_vae' }
if ($TenBit)               { $a += '--10bit' }
if ($OffloadCpu) {
  $a += @('--dit_offload_device', 'cpu', '--vae_offload_device', 'cpu')
  if ($BlocksToSwap -gt 0) { $a += @('--blocks_to_swap', $BlocksToSwap, '--swap_io_components') }
  if ($CacheModels)        { $a += @('--cache_dit', '--cache_vae') }
}

Write-Host "===== 方案三：SeedVR2 批量放大 =====" -ForegroundColor White
Write-Step 1 2 "参数确认"
Write-Detail "档位      : $Profile"
Write-Detail "DiT 模型  : $(if ($DitModel) { $DitModel } else { '（用 CLI 默认 3B FP8）' })"
Write-Detail "目标短边  : ${Resolution}p（上限 $MaxResolution）"
Write-Detail "批大小    : $BatchSize 帧/批，重叠 $TemporalOverlap 帧"
$swapNote = if ($OffloadCpu -and $BlocksToSwap -gt 0) { '（已启用）' } else { '' }
Write-Detail "BlockSwap : $BlocksToSwap 层$swapNote"
Write-Detail "输出目录  : $OutDir"
Write-Detail "编码后端  : $VideoBackend$(if ($TenBit) { '（10bit / x265）' } else { '（x264 / H.264）' })"
if ($FfmpegExe) { Write-Detail "ffmpeg    : $FfmpegExe" }

# 单文件模式下 CLI 会自己决定落盘文件名，用「起始时间戳」判断哪些文件是本次新产出的，
# 比对比文件名集合更可靠（同名文件被覆盖也能认出来）。
$watch = @($OutDir)
if (-not $isDir) { $watch += (Split-Path $InputPath -Parent) }
$startTime = Get-Date

# 目录模式的预检：CLI 是以「整个目录」为单位调用的，没法让它只挑几个文件跑，
# 所以必须在开跑前先看一遍——全都已存在就直接退出，别白算几小时。
# （只存在一部分时没法跳过那几个，只能全量重跑，这里给个提示。）
$pendingDirFiles = @()
if ($isDir) {
  foreach ($f in (Get-VideoFiles -Path $InputPath)) {
    $b = [IO.Path]::GetFileNameWithoutExtension($f.Name)
    if (-not (Test-Path (Join-Path $OutDir "${b}_${Resolution}p_seedvr2.mp4"))) { $pendingDirFiles += $f }
  }
  if ($pendingDirFiles.Count -eq 0 -and -not $Overwrite) {
    Write-Done "全部输出已存在，无需处理（加 -Overwrite 可强制重跑）"
    Write-Host "输出目录：$OutDir" -ForegroundColor Green
    exit 0
  }
  $totalDirFiles = @(Get-VideoFiles -Path $InputPath).Count
  if ($pendingDirFiles.Count -lt $totalDirFiles) {
    Write-Note "有 $($totalDirFiles - $pendingDirFiles.Count) 个文件已有输出，但 CLI 按目录调用无法跳过，本次会全部重跑"
  }
}

# ---------- 4. 开跑 ----------
Write-Step 2 2 "开始处理（首次运行会加载模型，耐心等）"
Push-Location $COMFY_DIR
try {
  $sw = [Diagnostics.Stopwatch]::StartNew()
  & $COMFY_PY @a
  $code = $LASTEXITCODE
  $sw.Stop()
} finally { Pop-Location }

if ($code -ne 0) {
  Write-Host ""
  Write-Note "SeedVR2 退出码 $code，常见原因："
  Write-Detail '显存不足(OOM)  -> 调小 -BatchSize，或加大 -BlocksToSwap（如 32），或换 3B/GGUF 模型'
  Write-Detail '参数被拒绝     -> 检查 -DitModel 是不是 models\SEEDVR2 里真实存在的文件名'
  Write-Detail '编码失败       -> 确认 ffmpeg 在 PATH 里；实在没有就加 -VideoBackend opencv（输出老编码 MPEG-4，体积大，不推荐）'
  exit $code
}

# ---------- 5. 收尾 ----------
# SeedVR2 的 CLI 只出画面、不处理音频，音轨得自己接回来（见 common.ps1 的 Restore-AudioTrack）
if (-not $isDir) {
  $base = [IO.Path]::GetFileNameWithoutExtension($InputPath)
  $new = @()
  foreach ($d in $watch) {
    $new += Get-ChildItem $d -File -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -ne $inFull -and
                           $_.LastWriteTime -ge $startTime -and
                           $_.Extension -match '^\.(mp4|mkv|mov|webm)$' }
  }
  if ($new.Count -gt 0) {
    $src = ($new | Sort-Object LastWriteTime -Descending)[0]
    $target = Join-Path $OutDir "${base}_${Resolution}p_seedvr2.mp4"
    if ((Test-Path $target) -and -not $Overwrite) {
      Write-Note "输出已存在：$target（加 -Overwrite 可覆盖）"
    } else {
      try {
        Move-Item -Path $src.FullName -Destination $target -Force -ErrorAction Stop
      } catch {
        Write-Note "移动输出失败：$($_.Exception.Message)"
        exit 1
      }
      if (-not (Test-Path $target)) {
        Write-Note "移动后找不到输出文件：$target"
        exit 1
      }
      [void](Restore-AudioTrack -Source $InputPath -Target $target)
      $mb = [math]::Round((Get-Item $target).Length / 1MB, 1)
      Write-Done ("完成，用时 {0:hh\:mm\:ss}，输出 {1} MB" -f $sw.Elapsed, $mb)
    }
  } else {
    Write-Note '跑完了但没定位到新文件，请检查上面日志里的输出路径'
    exit 1
  }
} else {
  # 目录模式下 CLI 输出的文件名与输入同名（只把扩展名统一成 mp4）。
  # 这里统一改名加上 _<分辨率>p_seedvr2 后缀，原因有两个：
  #   1) 与方案二（_4x_flashvsr）的命名保持一致，两个方案的产物能一眼区分；
  #   2) 与输入文件区分开；同目录用法已在上面被拒绝，这里只负责统一产物命名。
  $renamed = 0; $fixed = 0; $missing = 0
  foreach ($srcFile in (Get-VideoFiles -Path $InputPath)) {
    $base = [IO.Path]::GetFileNameWithoutExtension($srcFile.Name)
    $raw  = Join-Path $OutDir "$base.mp4"
    $dst  = Join-Path $OutDir "${base}_${Resolution}p_seedvr2.mp4"
    if (-not (Test-Path $raw)) { $missing++; Write-Note "没找到输出，跳过：$raw"; continue }
    $rawItem = Get-Item $raw
    if ($rawItem.LastWriteTime -lt $startTime.AddSeconds(-2)) {
      $missing++; Write-Note "输出不是本次生成的，跳过：$raw"; continue
    }
    if ((Test-Path $dst) -and -not $Overwrite) {
      Write-Note "输出已存在，跳过：$dst（加 -Overwrite 可覆盖）"
      continue
    }
    if ($raw -ne $dst) {
      try {
        Move-Item -Path $raw -Destination $dst -Force -ErrorAction Stop
      } catch {
        $missing++; Write-Note "移动输出失败：$($_.Exception.Message)"; continue
      }
    }
    if (-not (Test-Path $dst)) {
      $missing++; Write-Note "移动后找不到输出文件：$dst"; continue
    }
    $renamed++
    if (Restore-AudioTrack -Source $srcFile.FullName -Target $dst) { $fixed++ }
  }
  Write-Done ("处理完成，用时 {0:hh\:mm\:ss}" -f $sw.Elapsed)
  Write-Detail "已处理 $renamed 个文件"
  if ($fixed -gt 0) { Write-Detail "已为 $fixed 个输出回接音轨" }
  if ($missing -gt 0) {
    Write-Note "有 $missing 个输入文件没有得到输出，本次按失败退出（详见上面的「没找到输出」）"
    exit 1
  }
}

Write-Host ""
Write-Host "输出目录：$OutDir" -ForegroundColor Green

# 成功也显式 exit 0：脚本里跑过 ffmpeg/ffprobe/python 等原生命令，
# 不重置的话 $LASTEXITCODE 可能停在非 0，调用方会误判失败。
exit 0