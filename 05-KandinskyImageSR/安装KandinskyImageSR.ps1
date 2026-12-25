<#
  05-KandinskyImageSR\安装KandinskyImageSR.ps1
  作用：为方案五（图片超分 · Kandinsky ImageSR 2.0）准备节点运行环境。
        1) 装官方自定义节点 kandinsky-imagesr（支持 Flash 2B；4B 也可走 ComfyUI 0.50 原生节点）
        2) 装运行时 kandinsky-image-sr 1.2.0 与 diffusers / transformers（保留已验证的 PyTorch 栈）
        3) 冒烟测试：让 ComfyUI 真正加载一遍全部自定义节点
  说明：权重不在这里下载。启动器部署清单里有「下载」按钮：
        · Kandinsky Flash 2B / 4B INT8 权重（ModelScope 优先 + sha256）
        · Flash 本地配置包（model_index + transformer/vae 配置 + VAE）
        · 公共 VAE ae.safetensors（Kandinsky 4B 与 Z-Image 共用）
#>

param(
  [switch]$Latest,        # 追最新：已有节点更新到远端 HEAD
  [switch]$Uninstall,     # 卸载节点（保留 diffusers / transformers 等共享依赖）
  [switch]$Yes            # 卸载时跳过 DELETE 确认
)

. "$PSScriptRoot\..\common.ps1"

Write-Host "===== 方案五：Kandinsky ImageSR 2.0（图片超分） =====" -ForegroundColor White

if ($Uninstall) {
  Assert-ComfyStopped
  Remove-ProjectPath -Path (Join-Path $COMFY_NODES 'kandinsky-imagesr') -Label 'Kandinsky 节点' -Yes:$Yes
  Write-Note '权重与 VAE 不随节点卸载；diffusers / transformers 属共享依赖，保留'
  exit 0
}

# ---------- 1. 环境检查 ----------
Write-Step 1 6 "检查环境"
Show-Gpu
Assert-ComfyReady
if (Test-ComfyApi) {
  throw "ComfyUI 正在运行（$COMFY_URL）。请先在启动器里停止服务，再安装/升级节点，避免文件被占用。"
}
Write-Done "ComfyUI 虚拟环境已就绪：$COMFY_PY"
New-ProjectDirs

$free = (Get-PSDrive -Name (Split-Path $UPSCALE_ROOT -Qualifier).TrimEnd(':')).Free
if ($free -lt 10GB) {
  Write-Note "C 盘剩余空间 $([math]::Round($free/1GB,1)) GB；节点依赖 + 图片模型权重建议留 25 GB 以上"
}

$verFile = Join-Path $COMFY_DIR 'comfyui_version.py'
if (Test-Path $verFile) {
  $m = Select-String -Path $verFile -Pattern '__version__\s*=\s*"([^"]+)"' | Select-Object -First 1
  if ($m -and $m.Matches[0].Groups[1].Value -ne '0.50.0') {
    Write-Note "当前 ComfyUI $($m.Matches[0].Groups[1].Value)；Kandinsky 4B 的原生工作流需要 v0.50.0，建议先升级「ComfyUI 底座」"
  }
}

# 节点依赖会升级 diffusers / transformers；先把当前 PyTorch 栈锁住，防止被顺手换掉。
$torchConstraints = Join-Path $COMFY_DIR 'constraints-torch.txt'
if (-not (Test-Path $torchConstraints)) {
  $vers = & $COMFY_PY -c "import torch,torchvision,torchaudio;print('|'.join(v.__version__.split('+')[0] for v in (torch,torchvision,torchaudio)))"
  $parts = @("$vers".Trim().Split('|'))
  if ($LASTEXITCODE -ne 0 -or $parts.Count -ne 3) { throw '无法读取当前 PyTorch / torchvision / torchaudio 版本' }
  $lines = @(
    '# 由 05-KandinskyImageSR\安装KandinskyImageSR.ps1 补写：锁定本次验证通过的 PyTorch 栈',
    "torch==$($parts[0])",
    "torchvision==$($parts[1])",
    "torchaudio==$($parts[2])"
  )
  [IO.File]::WriteAllLines($torchConstraints, $lines, (New-Object Text.UTF8Encoding($false)))
  Write-Done "已锁定当前 PyTorch 栈：$($parts -join ' / ')"
}

# ---------- 2. 自定义节点 ----------
Write-Step 2 6 "安装 Kandinsky ImageSR 官方自定义节点"
$nodePin = Get-VersionPin -Section 'nodes' -Name 'kandinsky-image-sr'
# requirements.txt 里写的是 ".[gguf,convrot]"，不能在部署根目录直接 pip -r；依赖由本脚本装。
Install-ComfyNode -RepoUrl 'https://github.com/kandinskylab/kandinsky-image-sr.git' `
                  -DirName 'kandinsky-imagesr' `
                  -Commit $(if ($nodePin) { $nodePin.commit } else { '' }) `
                  -Latest:$Latest -SkipRequirements

# ---------- 3. 运行时 wheel ----------
Write-Step 3 6 "安装 kandinsky-image-sr 运行时（1.2.0）"
$wheelDir = Join-Path $COMFY_DIR '_wheels'
New-Item -ItemType Directory -Path $wheelDir -Force | Out-Null
$wheelName = 'kandinsky_image_sr-1.2.0-py3-none-any.whl'
$wheelPath = Join-Path $wheelDir $wheelName
$wheelSha = 'f72576fed4d05af863aa91ae14290848c02b753da9ec3f200910512863455cea'
$wheelSize = 29172

$wheelOk = $false
if (Test-Path $wheelPath) {
  if ((Get-Item $wheelPath).Length -eq $wheelSize -and `
      (Get-FileHash $wheelPath -Algorithm SHA256).Hash -eq $wheelSha.ToUpperInvariant()) {
    $wheelOk = $true
    Write-Detail "已存在且 SHA256 一致：$wheelPath"
  }
}
if (-not $wheelOk) {
  $proxy = Get-HfProxy
  $sources = @(
    @{ Name = 'ModelScope'; Proxy = ''; Url = 'https://modelscope.cn/api/v1/models/kandinskylab/Kandinsky-ImageSR-2.0-Flash-INT8-ConvRot/repo?Revision=master&FilePath=python%2Fkandinsky_image_sr-1.2.0-py3-none-any.whl' },
    @{ Name = 'hf-mirror';  Proxy = $proxy; Url = "$HF_ENDPOINT/kandinskylab/Kandinsky-ImageSR-2.0-Flash-INT8-ConvRot/resolve/main/python/kandinsky_image_sr-1.2.0-py3-none-any.whl" }
  )
  foreach ($src in $sources) {
    if (Test-Path $wheelPath) { Remove-Item $wheelPath -Force -ErrorAction SilentlyContinue }
    Write-Detail "尝试 $($src.Name)：$($src.Url)"
    $curlArgs = @('-L', '--fail', '-sS', '--retry', '3', '--retry-delay', '2', '--max-time', '120', '-o', $wheelPath)
    if ($src.Proxy) { $curlArgs += @('--proxy', $src.Proxy) }
    $curlArgs += $src.Url
    & curl.exe @curlArgs
    if ($LASTEXITCODE -eq 0 -and (Test-Path $wheelPath) -and
        (Get-Item $wheelPath).Length -eq $wheelSize -and
        (Get-FileHash $wheelPath -Algorithm SHA256).Hash -eq $wheelSha.ToUpperInvariant()) {
      $wheelOk = $true
      Write-Done "运行时 wheel 下载完成（$($src.Name)，SHA256 校验通过）"
      break
    }
    Write-Note "$($src.Name) 下载或校验失败，换下一个源"
  }
}
if (-not $wheelOk) { throw "运行时 wheel 下载/校验失败：$wheelPath`n请检查网络后重试，或手动把 $wheelName 放到该目录" }

# ---------- 4. 安装 Python 依赖 ----------
Write-Step 4 6 "安装 Python 依赖（diffusers 0.41 / transformers 5.20，PyTorch 不变）"
& $COMFY_PY -m pip install $wheelPath 'diffusers==0.41.0' 'transformers==5.20.2' 'huggingface-hub>=1.32,<2' -c $torchConstraints
if ($LASTEXITCODE -ne 0) { throw 'Kandinsky 依赖安装失败' }
Write-Done "依赖安装完成（PyTorch 已按 constraints-torch.txt 锁定）"

# ---------- 5. 校验依赖 ----------
Write-Step 5 6 "校验依赖版本"
& $COMFY_PY -c "from importlib.metadata import version; from packaging.version import Version; import diffusers, transformers, comfy_kitchen, kandinsky_image_sr; assert Version(diffusers.__version__) >= Version('0.41.0'), diffusers.__version__; assert Version(transformers.__version__) >= Version('5.20'), transformers.__version__; assert Version(version('comfy-kitchen')) >= Version('0.2.42'), version('comfy-kitchen'); print('diffusers', diffusers.__version__, '| transformers', transformers.__version__, '| comfy-kitchen', version('comfy-kitchen'), '| kandinsky-image-sr', version('kandinsky-image-sr'))"
if ($LASTEXITCODE -ne 0) { throw 'Kandinsky 依赖版本校验失败' }
Write-Done "依赖版本校验通过"

# ---------- 6. 冒烟测试 ----------
Write-Step 6 6 "冒烟测试：让 ComfyUI 真正加载一遍自定义节点"
Push-Location $COMFY_DIR
try {
  $out = & $COMFY_PY main.py --quick-test-for-ci 2>&1
  $code = $LASTEXITCODE
  # 与 02-FlashVSR 一致：只认节点导入失败的明确标志，不拿裸 Traceback 兜底（退出阶段有无害 Traceback）。
  $bad = $out | Select-String -Pattern 'Cannot import', 'Failed to import', 'ImportFailed', 'IMPORT FAILED'
  if ($bad) {
    Write-Note '节点导入报错，以下是最后 20 行：'
    $out | Select-Object -Last 20 | ForEach-Object { Write-Detail $_ }
    throw '自定义节点加载失败，请按上面日志排查（若当前是 0.47.3，请先升级 ComfyUI 底座到 v0.50.0）'
  }
  if ($code -ne 0) {
    $out | Select-Object -Last 10 | ForEach-Object { Write-Detail $_ }
    throw "ComfyUI 自检退出码 $code"
  }
  Write-Done '节点加载正常'
} finally { Pop-Location }

Write-Host ""
Write-Host "Kandinsky 节点安装完成。" -ForegroundColor Green
Write-Host "  1) 回启动器「环境 → 查看并处理」下载 Kandinsky / Z-Image 权重（下载按钮）" -ForegroundColor Gray
Write-Host "  2) 重启 ComfyUI，在左下角「工作流」打开 Kandinsky-ImageSR-*.json" -ForegroundColor Gray
Write-Host "  3) Flash 用自定义节点 + 本地配置包；4B 用 ComfyUI 0.50 原生节点 + 公共 ae.safetensors" -ForegroundColor DarkGray

if ($Latest) {
  $nodeDir = Join-Path $COMFY_NODES 'kandinsky-imagesr'
  $h = Get-GitHead -Path $nodeDir
  if ($h) { Set-VersionLock -Section 'nodes' -Name 'kandinsky-image-sr' -Value $h -Describe (Get-GitDescribe -Path $nodeDir) }
}

exit 0