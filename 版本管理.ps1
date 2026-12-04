<#
  版本管理.ps1
  作用：一眼看清「锁定的版本 / 实际安装的版本 / 远端有没有新版」，
        并按组件执行更新或卸载。安装脚本负责真正的安装逻辑，这里只做编排。

  示例：
    .\版本管理.ps1                         # 看状态
    .\版本管理.ps1 -CheckRemote            # 顺便对比远端最新（会联网）
    .\版本管理.ps1 -Update flashvsr        # 把 FlashVSR 更新到远端最新并回写锁
    .\版本管理.ps1 -Update all             # 依次更新底座 / FlashVSR / SeedVR2
    .\版本管理.ps1 -Uninstall seedvr2      # 卸载 SeedVR2 节点与权重
    .\版本管理.ps1 -Uninstall comfyui -Yes # 连底座一起删（危险，-Yes 跳过确认）

  组件名：comfyui / flashvsr / seedvr2 / all
#>

param(
  [switch]$CheckRemote,
  [ValidateSet('comfyui', 'flashvsr', 'seedvr2', 'all')]
  [string[]]$Update = @(),
  [ValidateSet('comfyui', 'flashvsr', 'seedvr2', 'all')]
  [string[]]$Uninstall = @(),
  [switch]$Yes
)

. "$PSScriptRoot\common.ps1"

if ($Update.Count -gt 0 -and $Uninstall.Count -gt 0) {
  throw '-Update 与 -Uninstall 不能同时使用'
}

$Components = [ordered]@{
  comfyui  = @{ Label = 'ComfyUI 底座'; Script = '00-ComfyUI底座\安装ComfyUI.ps1' }
  flashvsr = @{ Label = 'FlashVSR';     Script = '02-FlashVSR\安装FlashVSR.ps1' }
  seedvr2  = @{ Label = 'SeedVR2';      Script = '03-SeedVR2\安装SeedVR2.ps1' }
}
$Order = @('comfyui', 'flashvsr', 'seedvr2')

function Get-ComponentList {
  param([string[]]$Names)
  if ($Names -contains 'all') { return $Order }
  return @($Order | Where-Object { $Names -contains $_ })
}

function Show-GitState {
  param([string]$Label, [string]$Path, $Pin)
  $pinDesc = if ($Pin -and $Pin.describe) { $Pin.describe }
             elseif ($Pin -and $Pin.commit) { $Pin.commit.Substring(0, 7) }
             else { '未锁定' }
  if (-not (Test-Path (Join-Path $Path '.git'))) {
    Write-Host ("  {0,-22} {1,-28} 锁 {2}" -f $Label, '未安装', $pinDesc)
    return
  }
  $head = Get-GitHead -Path $Path
  $desc = Get-GitDescribe -Path $Path
  $flags = @()
  if ($Pin -and $Pin.commit -and $head -ne $Pin.commit) { $flags += '与锁不同' }
  if (Test-GitDirty -Path $Path) { $flags += '有本地改动' }
  $flagText = if ($flags.Count) { '[' + ($flags -join '，') + ']' } else { '[一致]' }
  Write-Host ("  {0,-22} {1,-28} 锁 {2}  {3}" -f $Label, $desc, $pinDesc, $flagText)
}

function Show-Status {
  Write-Host "===== 版本状态（versions.json 验证于 $((Get-Versions).verified_at)）=====" -ForegroundColor White

  $comfyPin = Get-VersionPin -Section 'comfyui'
  if (Test-Path (Join-Path $COMFY_DIR 'main.py')) {
    Show-GitState -Label 'ComfyUI 底座' -Path $COMFY_DIR -Pin $comfyPin
  } else {
    Write-Host ("  {0,-22} {1,-28} 锁 {2}" -f 'ComfyUI 底座', '未安装', $comfyPin.describe)
  }

  $nodePins = Get-VersionPin -Section 'nodes'
  foreach ($name in @('ComfyUI-VideoHelperSuite', 'ComfyUI-FlashVSR_Ultra_Fast', 'seedvr2_videoupscaler', 'ComfyUI-Manager')) {
    Show-GitState -Label $name -Path (Join-Path $COMFY_NODES $name) -Pin $nodePins.PSObject.Properties[$name].Value
  }

  foreach ($d in @('FlashVSR-v1.1', 'FlashVSR', 'SEEDVR2')) {
    $p = Join-Path $COMFY_MODEL $d
    $state = if (Test-Path $p) { '已下载' } else { '未下载' }
    Write-Host ("  {0,-22} {1,-28}" -f "权重 $d", $state)
  }

  if ($CheckRemote) { Show-Remote }
}

function Show-Remote {
  Write-Host ""
  Write-Host "===== 远端最新（git ls-remote / HF API）=====" -ForegroundColor White
  $gitTargets = @(
    @{ Label = 'ComfyUI 底座'; Path = $COMFY_DIR; Repo = 'https://github.com/comfyanonymous/ComfyUI.git' },
    @{ Label = 'VideoHelperSuite'; Path = (Join-Path $COMFY_NODES 'ComfyUI-VideoHelperSuite'); Repo = 'https://github.com/Kosinkadink/ComfyUI-VideoHelperSuite.git' },
    @{ Label = 'FlashVSR 节点'; Path = (Join-Path $COMFY_NODES 'ComfyUI-FlashVSR_Ultra_Fast'); Repo = 'https://github.com/lihaoyun6/ComfyUI-FlashVSR_Ultra_Fast.git' },
    @{ Label = 'SeedVR2 节点'; Path = (Join-Path $COMFY_NODES 'seedvr2_videoupscaler'); Repo = 'https://github.com/numz/ComfyUI-SeedVR2_VideoUpscaler.git' },
    @{ Label = 'ComfyUI-Manager'; Path = (Join-Path $COMFY_NODES 'ComfyUI-Manager'); Repo = 'https://github.com/ltdrdata/ComfyUI-Manager.git' }
  )
  foreach ($t in $gitTargets) {
    $line = & git ls-remote $t.Repo HEAD 2>$null | Select-Object -First 1
    $remote = if ($line) { ("$line".Split("`t")[0]).Trim() } else { '' }
    if (-not $remote) { Write-Host ("  {0,-22} 查询失败" -f $t.Label); continue }
    $have = Get-GitHead -Path $t.Path
    $mark = if ($have -and $have -eq $remote) { '[已是最新]' } elseif ($have) { '[可更新]' } else { '' }
    Write-Host ("  {0,-22} 远端 {1}  已装 {2}  {3}" -f $t.Label, $remote.Substring(0, 7),
                                                   $(if ($have) { $have.Substring(0, 7) } else { '-' }), $mark)
  }

  foreach ($repo in @('JunhaoZhuang/FlashVSR-v1.1', 'numz/SeedVR2_comfyUI', 'AInVFX/SeedVR2_comfyUI')) {
    $remote = Get-HfRevision -Repo $repo
    $pin = Get-VersionPin -Section 'hf' -Name $repo
    $mark = if ($remote -and $pin -and $remote -ne $pin) { '[可更新]' } elseif ($remote) { '[已是最新]' } else { '[查询失败]' }
    Write-Host ("  {0,-22} 远端 {1}  锁 {2}  {3}" -f $repo,
                                                  $(if ($remote) { $remote.Substring(0, 7) } else { '-' }),
                                                  $(if ($pin) { $pin.Substring(0, 7) } else { '-' }), $mark)
  }
}

function Invoke-Update {
  $names = Get-ComponentList -Names $Update
  foreach ($name in $names) {
    $c = $Components[$name]
    $script = Join-Path $PSScriptRoot $c.Script
    Write-Host ""
    Write-Host "===== 更新 $($c.Label)（-Latest）=====" -ForegroundColor White
    $global:LASTEXITCODE = 0
    & $script -Latest
    if ($LASTEXITCODE -ne 0) { throw "$($c.Label) 更新失败（退出码 $LASTEXITCODE）" }
  }
  Write-Host ""
  Write-Done "更新完成；安装脚本自检通过后已把新版本回写 versions.json"
}

function Invoke-Uninstall {
  $names = Get-ComponentList -Names $Uninstall
  foreach ($name in $names) {
    Assert-ComfyStopped
    $targets = switch ($name) {
      'comfyui'  { @(@{ Path = $COMFY_DIR; Label = 'ComfyUI 底座（含全部节点与模型）' }) }
      'flashvsr' {
        @(
          @{ Path = (Join-Path $COMFY_NODES 'ComfyUI-FlashVSR_Ultra_Fast'); Label = 'FlashVSR 节点' },
          @{ Path = (Join-Path $COMFY_MODEL 'FlashVSR-v1.1'); Label = 'FlashVSR v1.1 权重' },
          @{ Path = (Join-Path $COMFY_MODEL 'FlashVSR'); Label = 'FlashVSR v1 权重（如装过）' }
        )
      }
      'seedvr2'  {
        @(
          @{ Path = (Join-Path $COMFY_NODES 'seedvr2_videoupscaler'); Label = 'SeedVR2 节点' },
          @{ Path = (Join-Path $COMFY_MODEL 'SEEDVR2'); Label = 'SeedVR2 权重' }
        )
      }
    }
    Write-Host ""
    Write-Host "===== 卸载 $($Components[$name].Label) =====" -ForegroundColor White
    foreach ($t in $targets) {
      Remove-ProjectPath -Path $t.Path -Label $t.Label -Yes:$Yes
    }
  }
  if ($Uninstall -contains 'flashvsr') {
    Write-Note 'VideoHelperSuite / ComfyUI-Manager 是公共组件，保留未删'
  }
}

if ($Uninstall.Count -gt 0) {
  Invoke-Uninstall
} elseif ($Update.Count -gt 0) {
  Invoke-Update
} else {
  Show-Status
}

exit 0
