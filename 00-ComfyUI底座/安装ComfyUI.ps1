<#
  00-ComfyUI底座\安装ComfyUI.ps1
  作用：为方案二(FlashVSR)与方案三(SeedVR2)准备同一个 ComfyUI 运行环境。
        只装底座，不装任何超分节点，节点由各自方案的安装脚本负责。
  产出：C:\AI\ComfyUI  +  C:\AI\ComfyUI\.venv（Python 3.12 + CUDA 版 PyTorch）
#>

param(
  [switch]$Latest,        # 追最新：已有 ComfyUI 更新到远端 HEAD
  [switch]$Uninstall,     # 卸载 ComfyUI 底座（连同全部节点与模型）
  [switch]$Yes            # 卸载时跳过 DELETE 确认
)

. "$PSScriptRoot\..\common.ps1"

Write-Host "===== 方案底座：安装 ComfyUI =====" -ForegroundColor White

if ($Uninstall) {
  Assert-ComfyStopped
  Remove-ProjectPath -Path $COMFY_DIR -Label 'ComfyUI 底座（含全部节点与模型）' -Yes:$Yes
  exit 0
}

# ---------- 1. 环境检查 ----------
Write-Step 1 6 "检查环境（显卡 / git / Python 3.12+ / 磁盘）"
Show-Gpu
if (-not (Test-Cmd 'git')) { throw '未找到 git，请先安装 Git for Windows' }
Write-Detail "git 版本：$((& git --version))"

$basePy = Get-BasePython
if (-not $basePy) {
  throw @"
未找到 Python 3.12 / 3.13。请任选一种方式安装后重跑：
  1) py install 3.12          （Windows 官方启动器，最简单）
  2) winget install Python.Python.3.12
  3) 到 python.org 下载 3.12 安装包
"@
}
$pyVer = & $basePy --version
Write-Done "基础 Python：$basePy（$pyVer）"

New-ProjectDirs
Write-Done "目录就绪：$UPSCALE_ROOT（程序/模型）、$UPSCALE_IO（素材/输出）"

# ---------- 2. 拉取 ComfyUI ----------
Write-Step 2 6 "拉取 ComfyUI 源码"
$comfyPin = Get-VersionPin -Section 'comfyui'
if (Test-Path (Join-Path $COMFY_DIR 'main.py')) {
  if ($Latest) {
    Update-GitRepo -Path $COMFY_DIR
  } else {
    $pinCommit = if ($comfyPin) { $comfyPin.commit } else { '' }
    $head = Get-GitHead -Path $COMFY_DIR
    if ($pinCommit -and $head -and $head -ne $pinCommit) {
      # 启动器「升级」按钮走这里：把已有底座切到 versions.json 锁定的版本，再重装依赖。
      # 运行中切源码会撞文件占用，也和当前进程里的模块版本不一致，先要求停服务。
      if (Test-ComfyApi) {
        throw "ComfyUI 正在运行（$COMFY_URL）。请先在启动器里停止服务，再点「升级」。"
      }
      $have = Get-GitDescribe -Path $COMFY_DIR
      $want = if ($comfyPin.describe) { $comfyPin.describe } else { $pinCommit.Substring(0, 7) }
      Write-Note "已有版本 $have，准备切换到锁定的 $want（$($pinCommit.Substring(0, 7))）"
      Update-GitRepo -Path $COMFY_DIR -Target $pinCommit
      Write-Done "已切换到锁定版本 $want"
    } else {
      $have = Get-GitDescribe -Path $COMFY_DIR
      $want = if ($comfyPin) { $comfyPin.describe } else { '未锁定' }
      Write-Done "已存在（$have，锁 $want），版本一致，保留当前版本；加 -Latest 可更新"
    }
  }
} else {
  $comfyCloned = $false
  foreach ($u in (Get-GitUrlCandidates -Url 'https://github.com/comfyanonymous/ComfyUI.git')) {
    if (Test-Path $COMFY_DIR) { Remove-Item $COMFY_DIR -Recurse -Force -ErrorAction SilentlyContinue }
    & git clone $u $COMFY_DIR
    if ($LASTEXITCODE -eq 0) { $comfyCloned = $true; break }
    Write-Note "克隆失败：$u"
  }
  if (-not $comfyCloned) { throw '克隆 ComfyUI 失败（直连与 ghproxy 镜像都不可用），请检查网络/代理' }
  & git -C $COMFY_DIR remote set-url origin 'https://github.com/comfyanonymous/ComfyUI.git' 2>$null
  if ($comfyPin -and -not $Latest) {
    & git -C $COMFY_DIR checkout --detach $comfyPin.commit 2>$null
    if ($LASTEXITCODE -ne 0) { throw "ComfyUI 切换到锁定版本 $($comfyPin.commit) 失败" }
    Write-Done "已克隆并锁定到 $($comfyPin.describe)"
  } else {
    Write-Done "已克隆到 $COMFY_DIR（最新版）"
  }
}

# ---------- 3. 建虚拟环境 ----------
Write-Step 3 6 "创建虚拟环境 .venv"
if (Test-Path $COMFY_PY) {
  Write-Done "已存在，跳过"
} else {
  & $basePy -m venv $COMFY_VENV
  if ($LASTEXITCODE -ne 0) { throw '创建虚拟环境失败' }
  Write-Done "已创建：$COMFY_VENV"
}
& $COMFY_PY -m pip install --upgrade pip setuptools wheel | Out-Null
Write-Done "pip 已升级"

# ---------- 4. 安装 CUDA 版 PyTorch ----------
Write-Step 4 6 "安装 CUDA 版 PyTorch（按 CUDA 13.0 -> 12.8 -> 12.6 依次尝试）"
$indexes = @(
  @{ Url = 'https://download.pytorch.org/whl/cu130'; Name = 'CUDA 13.0' },
  @{ Url = 'https://download.pytorch.org/whl/cu128'; Name = 'CUDA 12.8' },
  @{ Url = 'https://download.pytorch.org/whl/cu126'; Name = 'CUDA 12.6' }
)
$torchOk = $false
foreach ($idx in $indexes) {
  # 镜像开关：仅当设置了 PIP_TORCH_INDEX_CU130 时，把 CUDA 13.0 档的索引换成国内镜像；
  # 未设置时行为与原来完全一致（仍走 download.pytorch.org）。
  $idxUrl = $idx.Url
  if ($idx.Name -eq 'CUDA 13.0' -and $env:PIP_TORCH_INDEX_CU130) { $idxUrl = $env:PIP_TORCH_INDEX_CU130 }
  # 版本按索引分别锁：cu128 的 torch 最高只到 2.11.0，不能和 cu130 共用一套版本号。
  $torchSpecs = @(switch ($idx.Name) {
    'CUDA 12.8' { 'torch==2.11.0'; 'torchvision==0.26.0'; 'torchaudio==2.11.0' }
    default     { 'torch==2.14.0'; 'torchvision==0.29.0'; 'torchaudio==2.11.0' }
  })
  Write-Detail "尝试 $($idx.Name) ...（索引 $idxUrl）"
  Write-Detail "版本：$($torchSpecs -join ' / ')"
  & $COMFY_PY -m pip install @torchSpecs --index-url $idxUrl
  if ($LASTEXITCODE -ne 0) { Write-Note "$($idx.Name) 安装失败，换下一个"; continue }

  & $COMFY_PY -c "import torch,sys;print('torch',torch.__version__,'| cuda',torch.version.cuda,'| 可用',torch.cuda.is_available());sys.exit(0 if torch.cuda.is_available() else 1)"
  if ($LASTEXITCODE -eq 0) {
    $torchOk = $true
    # 把实际装上的版本写成 constraints：后续 ComfyUI / 节点 pip install 都带 -c，
    # 防止某个 requirements 顺手把 PyTorch 升/降级，破坏已经验证过的 CUDA 组合。
    $vers = & $COMFY_PY -c "import torch,torchvision,torchaudio;print('|'.join(v.__version__.split('+')[0] for v in (torch,torchvision,torchaudio)))"
    $parts = @("$vers".Trim().Split('|'))
    if ($LASTEXITCODE -eq 0 -and $parts.Count -eq 3) {
      $torchConstraints = Join-Path $COMFY_DIR 'constraints-torch.txt'
      $lines = @(
        '# 由 00-ComfyUI底座\安装ComfyUI.ps1 自动生成：锁定本次验证通过的 PyTorch 栈',
        "torch==$($parts[0])",
        "torchvision==$($parts[1])",
        "torchaudio==$($parts[2])"
      )
      [IO.File]::WriteAllLines($torchConstraints, $lines, (New-Object Text.UTF8Encoding($false)))
      Write-Done "$($idx.Name) 就绪且 CUDA 可用（已锁定 $($parts -join ' / ')）"
    } else {
      Write-Done "$($idx.Name) 就绪且 CUDA 可用"
      Write-Note '未能写入 constraints-torch.txt，后续依赖仍可能改动 PyTorch 版本'
    }
    break
  }
  Write-Note "$($idx.Name) 装上了但 CUDA 不可用（多半是驱动太旧），换下一个"
}
if (-not $torchOk) {
  Write-Note 'PyTorch CUDA 安装未成功。请先更新 NVIDIA 驱动到最新版，再重跑本脚本。'
  throw 'PyTorch 环境未就绪'
}

# ---------- 5. 安装 ComfyUI 依赖 ----------
Write-Step 5 6 "安装 ComfyUI 依赖"
Push-Location $COMFY_DIR
try {
  $pipArgs = @('-r', 'requirements.txt')
  $torchConstraints = Join-Path $COMFY_DIR 'constraints-torch.txt'
  if (Test-Path $torchConstraints) { $pipArgs += @('-c', $torchConstraints) }
  & $COMFY_PY -m pip install @pipArgs
  if ($LASTEXITCODE -ne 0) { throw '安装 ComfyUI requirements.txt 失败' }
} finally { Pop-Location }
Write-Done "ComfyUI 依赖安装完成"

# ---------- 6. 安装 ComfyUI-Manager ----------
Write-Step 6 6 "安装 ComfyUI-Manager（后续装节点/查缺失节点都用它）"
$mgrPin = Get-VersionPin -Section 'nodes' -Name 'ComfyUI-Manager'
Install-ComfyNode -RepoUrl 'https://github.com/ltdrdata/ComfyUI-Manager.git' `
                  -DirName 'ComfyUI-Manager' -Commit $(if ($mgrPin) { $mgrPin.commit } else { '' }) `
                  -Latest:$Latest

# 走到这里说明底座、PyTorch、依赖、Manager 都装完了；-Latest 的版本才算验证通过，回写锁文件。
if ($Latest) {
  $head = Get-GitHead -Path $COMFY_DIR
  if ($head) { Set-VersionLock -Section 'comfyui' -Value $head -Describe (Get-GitDescribe -Path $COMFY_DIR) }
  $mgrCommit = Get-GitHead -Path (Join-Path $COMFY_NODES 'ComfyUI-Manager')
  if ($mgrCommit) {
    Set-VersionLock -Section 'nodes' -Name 'ComfyUI-Manager' -Value $mgrCommit `
                    -Describe (Get-GitDescribe -Path (Join-Path $COMFY_NODES 'ComfyUI-Manager'))
  }
}

Write-Host ""
Write-Host "底座安装完成。" -ForegroundColor Green
Write-Host "启动方式：powershell -File `"$PSScriptRoot\启动ComfyUI.ps1`"" -ForegroundColor Gray
Write-Host "浏览器打开：http://127.0.0.1:8188" -ForegroundColor Gray
exit 0