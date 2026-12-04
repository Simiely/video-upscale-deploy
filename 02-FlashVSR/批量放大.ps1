<#
  02-FlashVSR\批量放大.ps1
  作用：不开网页、纯命令行批量跑 FlashVSR 超分。
        原理：ComfyUI 本身是个 HTTP 服务，脚本把「工作流」以 API 格式 POST 给
              http://127.0.0.1:8188/prompt，等它跑完再把结果文件搬走。
              这样就能丢一个文件夹进去，出来一批成品。

  示例：
    # 4 倍放大整个输入目录（4090 建议这么跑）
    .\批量放大.ps1 -InputPath "E:\VideoUpscale\input" -Scale 4

    # 12G 显存（4070S）：长视频用 tiny-long，省显存
    .\批量放大.ps1 -InputPath "a.mp4" -Mode tiny-long -Scale 4

    # 追求画质：full 模式（更吃显存，适合 4090）
    .\批量放大.ps1 -InputPath "a.mp4" -Mode full -Scale 4

    # ComfyUI 还没开，让脚本自己拉起来
    .\批量放大.ps1 -InputPath "E:\VideoUpscale\input" -AutoStart
#>

param(
  [Parameter(Mandatory = $true)][string]$InputPath,
  [ValidateSet(2, 3, 4)][int]$Scale = 4,
  [ValidateSet('tiny', 'tiny-long', 'full')][string]$Mode = 'tiny',
  [ValidateSet('FlashVSR-v1.1', 'FlashVSR')][string]$Model = 'FlashVSR-v1.1',
  [switch]$NoTiledDit,          # 显存够大可以关掉，换速度
  [switch]$NoTiledVae,
  [switch]$UnloadDit,           # 解码前先卸下 DiT，压低显存峰值
  [int]$Seed = 0,
  [int]$Crf = 17,               # 只对 CPU 编码器(h264/h265-mp4)有效
  [int]$Bitrate = 10,           # 只对 nvenc 格式有效，单位 Mbps
  [ValidateSet('video/h264-mp4', 'video/h265-mp4', 'video/nvenc_h264-mp4', 'video/nvenc_hevc-mp4')]
  [string]$Format = 'video/h264-mp4',
  [string]$OutDir = '',
  [string]$Url = '',
  [int]$TimeoutSec = 14400,
  [switch]$AutoStart,           # 服务没在跑时自动启动 ComfyUI
  [switch]$HasAudio,            # 强制按「有音轨」连接 audio（ffprobe 判断不了时必填）
  [switch]$NoAudio,             # 强制按「无音轨」处理，不把 audio 接进工作流
  [switch]$Overwrite
)

. "$PSScriptRoot\..\common.ps1"

if ($HasAudio -and $NoAudio) {
  throw '-HasAudio 与 -NoAudio 只能二选一'
}
# 没 ffprobe 就完全判断不了音轨；批量目录里可能有有声也有无声的素材，
# 所以不能用一个默认值蒙过去，必须让用户明确二选一。
if (-not $HasAudio -and -not $NoAudio -and -not (Get-FfprobeExe)) {
  throw @"
未找到 ffprobe，无法判断素材有没有音轨。
  1) 装完整版 ffmpeg（含 ffprobe）后重跑；或
  2) 显式指定：-HasAudio（素材都有音轨）/ -NoAudio（素材都没有音轨）
"@
}

if ($Url) { $COMFY_URL = $Url }

# ---------- 1. 准备 ----------
$nodeDir = Join-Path $COMFY_NODES 'ComfyUI-FlashVSR_Ultra_Fast'
if (-not (Test-Path $nodeDir)) { throw "未安装 FlashVSR 节点，请先运行 安装FlashVSR.ps1" }
if (-not (Test-Path (Join-Path $COMFY_MODEL "$Model"))) {
  throw "未找到模型目录 $COMFY_MODEL\$Model，请先运行 安装FlashVSR.ps1"
}

if (-not $OutDir) { $OutDir = $OUTPUT_DIR }
if (-not (Test-Path $OutDir)) { New-Item -ItemType Directory -Path $OutDir -Force | Out-Null }

# ComfyUI 的输出根由启动参数 --output-directory 决定（启动器与 启动ComfyUI.ps1 都传 $OUTPUT_DIR）。
# 这里必须跟着 $OUTPUT_DIR 走：写死 $COMFY_DIR\output 的话，一旦输出根被指到别处，
# 下面按差集取产物就会一个都找不到（v1.9.1 修）。
$comfyOutDir = Join-Path $OUTPUT_DIR 'upscaled'
if (-not (Test-Path $comfyOutDir)) { New-Item -ItemType Directory -Path $comfyOutDir -Force | Out-Null }

# ---------- 2. 确保 ComfyUI 在跑 ----------
Write-Step 1 3 "检查 ComfyUI 服务（$COMFY_URL）"
if (Test-ComfyApi) {
  Write-Done "服务在线"
} elseif ($AutoStart) {
  Write-Detail "服务未启动，正在后台拉起 ComfyUI ..."
  $log = Join-Path $COMFY_DIR 'comfy-api.log'
  # 自己拉起服务时也要显式指定输出根，否则和「启动器 / 启动ComfyUI.ps1 起的」不是同一个落点，
  # $comfyOutDir 就会指到空目录，跑完报"没找到输出文件"（v1.9.1 修）。
  Start-Process -FilePath $COMFY_PY `
                -ArgumentList @((Join-Path $COMFY_DIR 'main.py'), '--port', '8188', '--listen', '127.0.0.1',
                                '--output-directory', $OUTPUT_DIR) `
                -WorkingDirectory $COMFY_DIR -WindowStyle Hidden `
                -RedirectStandardOutput $log -RedirectStandardError "$log.err"
  if (-not (Wait-ComfyApi -TimeoutSec 300)) { throw "ComfyUI 启动超时，看看 $log.err" }
  Write-Done "服务已就绪"
} else {
  throw @"
ComfyUI 没在运行，脚本没法提交任务。二选一：
  1) 另开一个窗口先启动：powershell -File "$PSScriptRoot\..\00-ComfyUI底座\启动ComfyUI.ps1"
  2) 给本脚本加 -AutoStart 参数，让它自己拉起服务
"@
}

# ---------- 3. 逐个提交 ----------
$files = Get-VideoFiles -Path $InputPath
if ($files.Count -eq 0) { throw "输入路径下没有找到视频文件：$InputPath" }

$ok = 0; $fail = 0; $skip = 0
$total = $files.Count
$i = 0

foreach ($f in $files) {
  $i++
  $base = [IO.Path]::GetFileNameWithoutExtension($f.Name)
  $outFile = Join-Path $OutDir "${base}_${Scale}x_flashvsr.mp4"

  Write-Step $i $total "$($f.Name)  ->  $(Split-Path $outFile -Leaf)"

  if ((Test-Path $outFile) -and -not $Overwrite) {
    Write-Note '输出已存在，跳过（加 -Overwrite 可覆盖）'
    $skip++; continue
  }

  # 记下提交前已有的同名产物，跑完用差集精确取出本次结果，避免拿错旧文件
  $before = @(Get-ChildItem $comfyOutDir -File -Filter "$base`_*" -ErrorAction SilentlyContinue |
              ForEach-Object { $_.FullName })

  # 音轨决策：显式参数优先，否则逐文件探测。判断不了时**不猜**——
  # 猜「有」会让无音轨素材在 VHS 节点直接报错，猜「无」会静默丢掉原声。
  $hasAudio = $true
  if ($NoAudio) {
    $hasAudio = $false
  } elseif (-not $HasAudio) {
    $probe = Test-HasAudio -Path $f.FullName
    if ($null -eq $probe) {
      Write-Note "无法判断是否有音轨（ffprobe 读取失败）；请加 -HasAudio 或 -NoAudio 后重跑：$($f.Name)"
      $fail++; continue
    }
    $hasAudio = [bool]$probe
  }

  # API 格式工作流：节点ID -> 节点类型 + 输入
  #   1 VHS_LoadVideoPath  读视频成帧序列（0=IMAGE, 2=audio, 3=video_info）
  #   2 VHS_VideoInfo      从视频信息里取原始帧率（0=source_fps）
  #   3 FlashVSRNode       真正的超分
  #   4 VHS_VideoCombine   帧序列写回 mp4（有音轨时才接回原声）
  $prompt = @{
    '1' = @{
      class_type = 'VHS_LoadVideoPath'
      inputs = @{
        video = $f.FullName; force_rate = 0; custom_width = 0; custom_height = 0
        frame_load_cap = 0; skip_first_frames = 0; select_every_nth = 1
      }
    }
    '2' = @{
      class_type = 'VHS_VideoInfo'
      inputs = @{ video_info = @('1', 3) }
    }
    '3' = @{
      class_type = 'FlashVSRNode'
      inputs = @{
        frames = @('1', 0); model = $Model; mode = $Mode; scale = $Scale
        tiled_vae = (-not $NoTiledVae); tiled_dit = (-not $NoTiledDit)
        unload_dit = [bool]$UnloadDit; seed = $Seed
      }
    }
    '4' = @{
      class_type = 'VHS_VideoCombine'
      inputs = @{
        images = @('3', 0); frame_rate = @('2', 0); loop_count = 0
        filename_prefix = "upscaled/$base"; format = $Format
        pingpong = $false; save_output = $true
      }
    }
  }

  # 只有确认有音轨才连 audio 输入。VHS_LoadVideoPath 的 audio 是惰性取流，
  # 源文件没有音轨流时下游引用它会直接 "Output file does not contain any stream"。
  if ($hasAudio) { $prompt['4'].inputs['audio'] = @('1', 2) }

  # 编码质量参数按格式分派：h264/h265-mp4 用 crf，nvenc_* 用 bitrate+megabit。
  # 两套格式的 widget 定义不同（见 VideoHelperSuite 的 video_formats\*.json），
  # 给 nvenc 传 crf 不会报错但会被忽略，质量会锁死在默认码率上。
  if ($Format -like '*nvenc*') {
    $prompt['4'].inputs['bitrate'] = $Bitrate
    $prompt['4'].inputs['megabit'] = $true
  } else {
    $prompt['4'].inputs['crf'] = $Crf
  }

  $sw = [Diagnostics.Stopwatch]::StartNew()
  try {
    Invoke-ComfyPrompt -Prompt $prompt -TimeoutSec $TimeoutSec | Out-Null
  } catch {
    Write-Note "失败：$($_.Exception.Message)"
    $fail++; continue
  }
  $sw.Stop()

  $after = @(Get-ChildItem $comfyOutDir -File -Filter "$base`_*" -ErrorAction SilentlyContinue |
             ForEach-Object { $_.FullName })
  $new = @($after | Where-Object { $before -notcontains $_ } |
           Where-Object { [IO.Path]::GetExtension($_) -match '^\.(mp4|mkv|mov|webm)$' } |
           Sort-Object { (Get-Item $_).LastWriteTime } -Descending)

  if ($new.Count -eq 0) {
    Write-Note '跑完了但没找到输出文件，请到 ComfyUI 网页里看日志'
    $fail++; continue
  }

  try {
    Move-Item -Path $new[0] -Destination $outFile -Force -ErrorAction Stop
  } catch {
    Write-Note "移动输出失败：$($_.Exception.Message)"
    $fail++; continue
  }
  if (-not (Test-Path $outFile)) {
    Write-Note "移动后找不到输出文件：$outFile"
    $fail++; continue
  }
  $mb = [math]::Round((Get-Item $outFile).Length / 1MB, 1)
  Write-Done ("完成，用时 {0:hh\:mm\:ss}，输出 {1} MB" -f $sw.Elapsed, $mb)
  $ok++
}

Write-Host ""
Write-Host "全部结束：成功 $ok / 跳过 $skip / 失败 $fail" -ForegroundColor Green
Write-Host "输出目录：$OutDir" -ForegroundColor Gray
# 退出码要能让调用方（启动器 / 计划任务 / CI）看见失败。
# 成功也要显式 exit 0：脚本里跑过很多原生命令，$LASTEXITCODE 可能停在非 0 上。
if ($fail -gt 0) { exit 1 }
exit 0