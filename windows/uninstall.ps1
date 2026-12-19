# 卸载：从 Codex / Antigravity / WorkBuddy 的配置里删掉 BuddyPing 的钩子（改前备份成 *.bak-日期时间），
# 加 -RemoveFiles 再删掉 BuddyPing.exe、device.txt 和日志。
#   powershell -ExecutionPolicy Bypass -File windows\uninstall.ps1 [-RemoveFiles]
param(
  [switch]$RemoveFiles,
  [string]$HomeDir = $env:USERPROFILE,
  [string]$BinDir = (Join-Path $env:LOCALAPPDATA 'claudebuddy')
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'hooks-common.ps1')

foreach ($f in @((Join-Path $HomeDir '.codex\hooks.json'), (Join-Path $HomeDir '.workbuddy\settings.json'))) {
  if (-not (Test-Path $f)) { continue }
  $cfg = Read-JsonFile $f
  $n = Remove-BuddyGroups $cfg
  # install.ps1 也可能给 Codex 的 hooks.json 加了一行 description
  $d = $cfg.PSObject.Properties['description']
  # （agent-buddy-s3 是 v1.0.0 时的旧名字）
  if ($d -and ([string]$d.Value) -match '^(agent-done-buddy|agent-buddy-s3):') { $cfg.PSObject.Properties.Remove('description'); $n++ }
  if ($n -gt 0) { Write-JsonFile $f $cfg; Write-Host "已从 $f 删掉 BuddyPing 的条目" }
}
$f = Join-Path $HomeDir '.gemini\config\hooks.json'
if (Test-Path $f) {
  $cfg = Read-JsonFile $f
  if ($cfg.PSObject.Properties['claudebuddy']) {
    $cfg.PSObject.Properties.Remove('claudebuddy')
    Write-JsonFile $f $cfg
    Write-Host "已从 $f 删掉 claudebuddy 钩子"
  }
}
if ($RemoveFiles) {
  foreach ($d in @($BinDir, (Join-Path $HomeDir '.local\share\claudebuddy'))) {
    foreach ($name in @('BuddyPing.exe', 'device.txt', 'ping.log')) {
      $p = Join-Path $d $name
      if (Test-Path $p) { Remove-Item -LiteralPath $p -Force; Write-Host "已删除 $p" }
    }
  }
}
Write-Host '完成。'
