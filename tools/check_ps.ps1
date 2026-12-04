<#
  tools/check_ps.ps1
  作用：用 Windows PowerShell 自带的 parser 检查仓库里全部 .ps1 的语法。
        不依赖 PSScriptAnalyzer，发版前由 launcher\发版.py 调用。
#>

try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}

$root = Split-Path $PSScriptRoot -Parent
$bad = 0
Get-ChildItem $root -Recurse -Filter *.ps1 -File | ForEach-Object {
  $tokens = $null
  $errors = $null
  [System.Management.Automation.Language.Parser]::ParseFile($_.FullName, [ref]$tokens, [ref]$errors) | Out-Null
  if ($errors.Count -gt 0) {
    $bad++
    Write-Host ("语法错误：" + $_.FullName)
    $errors | ForEach-Object { Write-Host ("  " + $_.Message) }
  }
}

if ($bad -gt 0) {
  Write-Host "PowerShell 语法检查失败：$bad 个文件"
  exit 1
}
Write-Host "PowerShell 语法检查通过"
exit 0
