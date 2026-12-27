<#
  06-Wan2.2\安装Wan2.2.ps1
  作用：为方案五 / 六（Wan 2.2 5B + A14B GGUF）准备节点运行环境。
        1) 安装自定义节点 ComfyUI-GGUF（A14B 的 Q4_K_M 量化模型加载必需）
        2) 校验 gguf 依赖（ComfyUI 虚拟环境已带 gguf>=0.13.0 时不会重复升级）
        3) 冒烟测试：让 ComfyUI 真正加载一遍全部自定义节点
  说明：权重不在这里下载。启动器部署清单里有「下载」按钮：
        · 公共：UMT5-XXL 文本编码器
        · 5B：Wan 2.2 5B 扩散模型 + Wan 2.2 VAE
        · A14B：T2V / I2V 各高/低噪声 Q4_K_M GGUF + Wan 2.1 VAE + 4 步加速 LoRA ×4
#> 

param(
  [switch]$Latest,        # 追最新：已有节点更新到远端 HEAD
  [switch]$Uninstall,     # 卸载节点（权重保留）
  [switch]$Yes            # 卸载时跳过 DELETE 确认
)

. "$PSScriptRoot\..\common.ps1"

Write-Host "===== 方案五 / 六：Wan 2.2（本地视频生成） =====" -ForegroundColor White

if ($Uninstall) {
  Assert-ComfyStopped
  Remove-ProjectPath -Path (Join-Path $COMFY_NODES 'ComfyUI-GGUF') -Label 'ComfyUI-GGUF 节点' -Yes:$Yes
  Write-Note 'Wan 权重文件不随节点卸载，如需清理请手动删除 models 下对应文件'
  exit 0
}

# ---------- 1. 环境检查 ----------
Write-Step 1 3 "检查环境"
Show-Gpu
Assert-ComfyReady
if (Test-ComfyApi) {
  throw "ComfyUI 正在运行（$COMFY_URL）。请先在启动器里停止服务，再安装/升级节点，避免文件被占用。"
}
Write-Done "ComfyUI 虚拟环境已就绪：$COMFY_PY"
New-ProjectDirs

$free = (Get-PSDrive -Name (Split-Path $UPSCALE_ROOT -Qualifier).TrimEnd(':')).Free
if ($free -lt 60GB) {
  Write-Note "C 盘剩余空间 $([math]::Round($free/1GB,1)) GB；Wan 2.2 5B + A14B 全部权重约 65 GB，请留足空间"
}

# ---------- 2. 自定义节点 ----------
Write-Step 2 3 "安装 ComfyUI-GGUF 节点（A14B 量化模型加载用）"
$nodePin = Get-VersionPin -Section 'nodes' -Name 'ComfyUI-GGUF'
Install-ComfyNode -RepoUrl 'https://github.com/city96/ComfyUI-GGUF.git' `
                  -DirName 'ComfyUI-GGUF' `
                  -Commit $(if ($nodePin) { $nodePin.commit } else { '' }) `
                  -Latest:$Latest

# ---------- 3. 校验依赖 + 冒烟测试 ----------
Write-Step 3 3 "校验依赖并让 ComfyUI 真正加载一遍自定义节点"
& $COMFY_PY -c "import gguf; from importlib.metadata import version; print('gguf', version('gguf'))"
if ($LASTEXITCODE -ne 0) { throw 'gguf 依赖不可用，请检查 ComfyUI-GGUF 的 requirements 安装结果' }
Write-Done "gguf 依赖可用"

Push-Location $COMFY_DIR
try {
  $out = & $COMFY_PY main.py --quick-test-for-ci 2>&1
  $code = $LASTEXITCODE
  # 与 02-FlashVSR / 05-KandinskyImageSR 一致：只认节点导入失败的明确标志，不拿裸 Traceback 兜底。
  $bad = $out | Select-String -Pattern 'Cannot import', 'Failed to import', 'ImportFailed', 'IMPORT FAILED'
  if ($bad) {
    Write-Note '节点导入报错，以下是最后 20 行：'
    $out | Select-Object -Last 20 | ForEach-Object { Write-Detail $_ }
    throw '自定义节点加载失败，请按上面日志排查'
  }
  if ($code -ne 0) {
    $out | Select-Object -Last 10 | ForEach-Object { Write-Detail $_ }
    throw "ComfyUI 自检退出码 $code"
  }
  Write-Done '节点加载正常（含 UnetLoaderGGUF）'
} finally { Pop-Location }

Write-Host ""
Write-Host "Wan 2.2 节点安装完成。" -ForegroundColor Green
Write-Host "  1) 回启动器「环境 → 查看并处理」下载 Wan 2.2 公共 / 5B / A14B 权重（下载按钮）" -ForegroundColor Gray
Write-Host "  2) 重启 ComfyUI，在左下角「工作流 → Wan2.2」打开对应工作流" -ForegroundColor Gray
Write-Host "  3) 5B 用原生节点（8GB 显存即可）；A14B 用 Q4_K_M GGUF + 4 步 LoRA（12GB 建议先跑 640×640）" -ForegroundColor DarkGray

if ($Latest) {
  $nodeDir = Join-Path $COMFY_NODES 'ComfyUI-GGUF'
  $h = Get-GitHead -Path $nodeDir
  if ($h) { Set-VersionLock -Section 'nodes' -Name 'ComfyUI-GGUF' -Value $h -Describe (Get-GitDescribe -Path $nodeDir) }
}

exit 0