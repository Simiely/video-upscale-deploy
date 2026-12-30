<#
  02-FlashVSR\循环放大.ps1
  作用：把「无缝循环素材」放大到 2560×1440 / 24fps（4K 超采样后缩回），并保证循环点真正无缝。
        在 批量放大.ps1（FlashVSR 2x → 4K）外面套一层循环感知的预处理与后处理：

          源素材（任意帧率，建议 1080p）
            ↓ ① 重采样到目标帧率，取整循环长度 N 帧（N 必须是 4 的倍数）
            ↓ ② 首尾绕接：尾 WrapFrames 帧 + 全部 N 帧 + 头 WrapFrames 帧
            ↓ ③ FlashVSR 2x 放大（复用 批量放大.ps1，tiny-long，输出 4K）
            ↓ ④ 裁掉绕接帧 + 头部 WrapFrames 帧与"第二遍渲染"做线性融合（消接缝）
            ↓ ⑤ lanczos 缩回 2560×1440，H.264 高码率编码（无音轨）

  为什么必须这么做（实测结论，详见 docs/循环素材放大.md）：
    · FlashVSR 流式管线开头帧缺少前文、结尾帧被补帧冻结 → 首尾画质/细节与中间不一致；
    · 模型内部有 4 帧周期（每个 latent 出 4 帧，第 1 帧变化更大），循环长度不是 4 的倍数时
      接缝相位对不上；且同一内容两次渲染之间仍有约 0.8 的细节纹理差异（长程状态漂移）；
    · 绕接让边界有完整前后文；融合用"第二遍渲染"的同一内容做 1 秒线性过渡，内容对齐无重影；
    · 因此输出帧数必须是 4 的倍数：24fps×5s=120 可行，30fps×5s=150 不可行（脚本会直接报错）。

  示例：
    # 单文件（自动拉起 ComfyUI，成品落在源文件同目录）
    .\循环放大.ps1 -InputPath "D:\素材\01-古庙参禅.mp4" -AutoStart

    # 整个目录批量
    .\循环放大.ps1 -InputPath "D:\素材\动态制作" -AutoStart

    # 指定成品目录与编码质量
    .\循环放大.ps1 -InputPath "a.mp4" -OutDir "D:\成品" -Crf 6 -AutoStart
#>

param(
  [Parameter(Mandatory = $true)][string]$InputPath,
  [int]$OutWidth = 2560,                 # 成品宽（须为偶数）
  [int]$OutHeight = 1440,                # 成品高（须为偶数）
  [ValidateSet(24, 30)][int]$Fps = 24,   # 成品帧率；循环帧数 N 须被 4 整除（24fps×5s=120 可行）
  [int]$WrapFrames = 24,                 # 首尾绕接帧数，同时是接缝融合帧数（须为 4 的倍数）
  [ValidateSet(2, 3, 4)][int]$Scale = 2, # FlashVSR 倍率：1080p ×2 → 3840×2160 再缩回目标
  [ValidateSet('tiny', 'tiny-long', 'full')][string]$Mode = 'tiny-long',
  [int]$Crf = 6,                         # 成品 H.264 crf（6 ≈ 视觉无损，约 57 Mbps）
  [int]$FlashCrf = 15,                   # FlashVSR 4K 中间件 crf（只影响中间件，不影响成品）
  [string]$OutDir = '',                  # 成品目录；留空 = 源文件所在目录
  [string]$WorkDir = '',                 # 中间件目录；留空 = <UPSCALE_IO>\output\loop-work
  [int]$TimeoutSec = 7200,
  [switch]$AutoStart,                    # ComfyUI 没在跑时自动拉起
  [switch]$ReuseFlash,                   # 已存在 4K 中间件时跳过 FlashVSR，只重跑裁切/融合/编码
  [switch]$Overwrite
)

. "$PSScriptRoot\..\common.ps1"

# ---------- 0. 参数合法性检查（全部放最前，非法值提前 throw） ----------
if ($OutWidth -le 0 -or $OutHeight -le 0 -or ($OutWidth % 2) -ne 0 -or ($OutHeight % 2) -ne 0) {
  throw "OutWidth / OutHeight 必须是正偶数：$OutWidth x $OutHeight"
}
if ($WrapFrames -lt 4 -or ($WrapFrames % 4) -ne 0) {
  throw "WrapFrames 必须是不小于 4 的 4 的倍数（当前 $WrapFrames）——与模型内部 4 帧周期对齐"
}
if (-not $OutDir -and -not (Test-Path $InputPath)) {
  throw "输入路径不存在：$InputPath"
}

$ffmpeg = Get-FFmpegExe
if (-not $ffmpeg) { throw '未找到可用的 ffmpeg（需要 rawvideo + libx264 的完整构建）' }
$ffprobe = Get-FfprobeExe
if (-not $ffprobe) { throw '未找到 ffprobe，无法读取素材参数' }
# 让后续拉起的 ComfyUI / VHS 节点也能用到同一个完整版 ffmpeg
Enable-FfmpegOnPath | Out-Null

$nodeDir = Join-Path $COMFY_NODES 'ComfyUI-FlashVSR_Ultra_Fast'
if (-not (Test-Path $nodeDir)) { throw '未安装 FlashVSR 节点，请先运行 02-FlashVSR\安装FlashVSR.ps1' }
if (-not (Test-Path (Join-Path $COMFY_MODEL 'FlashVSR-v1.1'))) {
  throw '未找到 FlashVSR-v1.1 模型目录，请先运行 02-FlashVSR\安装FlashVSR.ps1'
}
if (-not $WorkDir) { $WorkDir = Join-Path $OUTPUT_DIR 'loop-work' }
if (-not (Test-Path $WorkDir)) { New-Item -ItemType Directory -Path $WorkDir -Force | Out-Null }

$files = Get-VideoFiles -Path $InputPath
if ($files.Count -eq 0) { throw "输入路径下没有找到视频文件：$InputPath" }

function Get-VideoStreamInfo {
  param([string]$Path)
  $raw = & $script:ffprobe -v error -select_streams v:0 -show_entries stream=width,height,nb_frames,duration -of default=noprint_wrappers=1 $Path 2>$null
  if ($LASTEXITCODE -ne 0 -or -not $raw) { return $null }
  $info = @{}
  foreach ($line in $raw) {
    $kv = $line -split '=', 2
    if ($kv.Count -eq 2) { $info[$kv[0].Trim()] = $kv[1].Trim() }
  }
  return $info
}

$ok = 0; $fail = 0; $skip = 0
$total = $files.Count
$idx = 0

foreach ($f in $files) {
  $idx++
  $base = [IO.Path]::GetFileNameWithoutExtension($f.Name)
  $outDirThis = if ($OutDir) { $OutDir } else { $f.DirectoryName }
  if (-not (Test-Path $outDirThis)) { New-Item -ItemType Directory -Path $outDirThis -Force | Out-Null }
  $outFile = Join-Path $outDirThis "${base}_${OutWidth}x${OutHeight}_${Fps}fps.mp4"

  Write-Step $idx $total "$($f.Name)  ->  $(Split-Path $outFile -Leaf)"

  if ((Test-Path $outFile) -and -not $Overwrite) {
    Write-Note '输出已存在，跳过（加 -Overwrite 可覆盖）'
    $skip++; continue
  }

  $info = Get-VideoStreamInfo -Path $f.FullName
  if (-not $info -or -not $info['duration']) {
    Write-Note '读不到视频参数（ffprobe 失败），跳过'
    $fail++; continue
  }
  $dur = [double]$info['duration']
  $srcW = [int]$info['width']; $srcH = [int]$info['height']
  $N = [int][math]::Round($dur * $Fps)
  if (($N % 4) -ne 0) {
    Write-Note "循环长度 ${N} 帧（$([math]::Round($dur,2))s × ${Fps}fps）不能被 4 整除，接缝无法相位对齐；请换 -Fps 或剪辑素材后重跑"
    $fail++; continue
  }
  if ($N -le ($WrapFrames * 2)) {
    Write-Note "素材太短（${N} 帧），不够绕接 ${WrapFrames} 帧"
    $fail++; continue
  }
  Write-Detail "源 ${srcW}x${srcH}，$([math]::Round($dur,3))s -> ${N} 帧 @ ${Fps}fps，绕接 ${WrapFrames} 帧"

  # 中间件目录必须是纯 ASCII：ComfyUI 的 VHS_LoadVideoPath 会校验输入路径，
  # 中文目录名会被判「Invalid file path」直接 400（成品目录/文件名不受影响，ffmpeg 认中文）
  if ($base -match '^[\x20-\x7E]+$') {
    $workTag = $base
  } else {
    $md5 = [Security.Cryptography.MD5]::Create()
    $hb = $md5.ComputeHash([Text.Encoding]::UTF8.GetBytes($base))
    $workTag = 'job_' + (-join ($hb[0..3] | ForEach-Object { $_.ToString('x2') }))
  }
  $work = Join-Path $WorkDir $workTag
  if (-not (Test-Path $work)) { New-Item -ItemType Directory -Path $work -Force | Out-Null }

  # ---------- ① 重采样到目标帧率（均匀 CFR + 精确 N 帧） ----------
  $s1 = Join-Path $work '01_cfr.mp4'
  & $ffmpeg -hide_banner -loglevel error -y -i $f.FullName -vf "fps=$Fps" -frames:v $N `
    -c:v libx264 -preset slow -crf 10 -pix_fmt yuv420p -an $s1
  if ($LASTEXITCODE -ne 0 -or -not (Test-Path $s1)) { Write-Note '步骤① 重采样失败'; $fail++; continue }

  # ---------- ② 首尾绕接：尾 W + 全部 N + 头 W ----------
  $s2 = Join-Path $work '02_wrap.mp4'
  $w = $WrapFrames
  # 注意：变量后紧跟冒号必须写 ${w}，否则 PowerShell 会把 "$w:end_frame" 当成作用域变量
  $fcWrap = "[0:v]split=3[a][b][c];" +
            "[a]trim=start_frame=$($N - $w):end_frame=${N},setpts=PTS-STARTPTS[tail];" +
            "[b]trim=start_frame=0:end_frame=${N},setpts=PTS-STARTPTS[full];" +
            "[c]trim=start_frame=0:end_frame=${w},setpts=PTS-STARTPTS[head];" +
            "[tail][full][head]concat=n=3:v=1:a=0,setpts=N/(${Fps}*TB)[v]"
  & $ffmpeg -hide_banner -loglevel error -y -i $s1 -filter_complex $fcWrap -map '[v]' -r $Fps `
    -c:v libx264 -preset slow -crf 10 -pix_fmt yuv420p -an $s2
  if ($LASTEXITCODE -ne 0 -or -not (Test-Path $s2)) { Write-Note '步骤② 绕接失败'; $fail++; continue }

  # ---------- ③ FlashVSR 放大（复用 批量放大.ps1） ----------
  $flashDir = Join-Path $work 'flash'
  $s3 = Join-Path $flashDir ("02_wrap_{0}x_flashvsr.mp4" -f $Scale)
  if ($ReuseFlash -and (Test-Path $s3)) {
    Write-Detail '复用已有 4K 中间件（-ReuseFlash），跳过 FlashVSR'
  } else {
    $flashArgs = @{
      InputPath  = $s2
      Scale      = $Scale
      Mode       = $Mode
      NoAudio    = $true
      Crf        = $FlashCrf
      OutDir     = $flashDir
      TimeoutSec = $TimeoutSec
      Overwrite  = $true
    }
    if ($AutoStart) { $flashArgs['AutoStart'] = $true }
    & "$PSScriptRoot\批量放大.ps1" @flashArgs
    if (-not (Test-Path $s3)) { Write-Note '步骤③ FlashVSR 放大失败'; $fail++; continue }
  }

  # ---------- ④⑤ 裁切 + 头部融合 + 缩回目标分辨率 + 编码 ----------
  # [pa] = 第一遍渲染的前 W 帧；[pb] = 绕接尾巴的第二遍渲染（同一内容，不同纹理）
  # 融合从纯 B 起步（与 [c] 末尾的上一帧时间连续），在 W 帧内线性过渡到纯 A
  $k = $w
  $blendExpr = "A*(N/$k)+B*(1-N/$k)"
  $fcFinal = "[0:v]split=3[a][b][c];" +
             "[a]trim=start_frame=${w}:end_frame=$($w + $k),setpts=PTS-STARTPTS[pa];" +
             "[b]trim=start_frame=$($w + $N):end_frame=$($w + $N + $k),setpts=PTS-STARTPTS[pb];" +
             "[pa][pb]blend=all_expr='$blendExpr'[bl];" +
             "[c]trim=start_frame=$($w + $k):end_frame=$($w + $N),setpts=PTS-STARTPTS[rest];" +
             "[bl][rest]concat=n=2:v=1:a=0,setpts=N/(${Fps}*TB),scale=${OutWidth}:${OutHeight}:flags=lanczos[v]"
  & $ffmpeg -hide_banner -loglevel error -y -i $s3 -filter_complex $fcFinal -map '[v]' -r $Fps `
    -c:v libx264 -preset slow -crf $Crf -pix_fmt yuv420p `
    -colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv `
    -an -movflags +faststart $outFile
  if ($LASTEXITCODE -ne 0 -or -not (Test-Path $outFile)) { Write-Note '步骤④ 融合/编码失败'; $fail++; continue }

  # ---------- 校验成品规格 ----------
  $outInfo = Get-VideoStreamInfo -Path $outFile
  $mb = [math]::Round((Get-Item $outFile).Length / 1MB, 1)
  $bad = @()
  if ([int]$outInfo['width'] -ne $OutWidth -or [int]$outInfo['height'] -ne $OutHeight) { $bad += "分辨率 $($outInfo['width'])x$($outInfo['height'])" }
  if ([int]$outInfo['nb_frames'] -ne $N) { $bad += "帧数 $($outInfo['nb_frames'])（期望 $N）" }
  if ($bad.Count -gt 0) {
    Write-Note ("成品规格不符：" + ($bad -join '，'))
    $fail++; continue
  }
  Write-Done "${OutWidth}x${OutHeight} / ${Fps}fps / ${N} 帧 / ${mb} MB"
  $ok++
}

Write-Host ""
Write-Host "全部结束：成功 $ok / 跳过 $skip / 失败 $fail" -ForegroundColor Green
Write-Host "中间件目录：$WorkDir" -ForegroundColor Gray
if ($fail -gt 0) { exit 1 }
exit 0
