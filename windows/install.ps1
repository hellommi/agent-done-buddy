# 一键安装：编译 BuddyPing，找到设备，把 Codex / Antigravity / WorkBuddy 的钩子写好。
# 用法（在仓库根目录）：
#   powershell -ExecutionPolicy Bypass -File windows\install.ps1
#   powershell -ExecutionPolicy Bypass -File windows\install.ps1 -Agents codex,antigravity
# 只改这三个文件里和 BuddyPing 有关的条目，改前各自备份成 *.bak-日期时间：
#   ~\.codex\hooks.json   ~\.gemini\config\hooks.json   ~\.workbuddy\settings.json
# 再运行一次等于更新；卸载用 uninstall.ps1。
param(
  [string[]]$Agents,                      # codex, antigravity, workbuddy；不填 = 装了哪个就配哪个
  [switch]$SkipBuild,                     # 不重新编译（BuddyPing.exe 已经在 -BinDir 里）
  [string]$HomeDir = $env:USERPROFILE,    # 测试用：换一个家目录
  [string]$BinDir = (Join-Path $env:LOCALAPPDATA 'claudebuddy')
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'hooks-common.ps1')

$exe = Join-Path $BinDir 'BuddyPing.exe'
if (-not $SkipBuild) { & (Join-Path $PSScriptRoot 'build.ps1') -OutDir $BinDir }
if (-not (Test-Path $exe)) { throw "找不到 $exe" }

# 1. 找设备，记住地址（device.txt）。找不到也继续：之后第一次发送时会再找。
Write-Host "`n找设备（名字是 Claude-XXXX）……"
$out = Join-Path $env:TEMP ('buddyping-find-' + [guid]::NewGuid().ToString('N') + '.txt')
$p = Start-Process -FilePath $exe -ArgumentList '--find' -Wait -PassThru -WindowStyle Hidden -RedirectStandardOutput $out
Get-Content $out -ErrorAction SilentlyContinue | ForEach-Object { Write-Host "  $_" }
Remove-Item $out -ErrorAction SilentlyContinue
$pairHow = '配对方法：Windows 设置 > 蓝牙和其他设备 > 添加设备 > 蓝牙，选 Claude-XXXX，设备屏幕上会出现 6 位数字，在电脑上输入它；装了 Claude 桌面版也可以在 开发者 > Open Hardware Buddy 里连接。'
if ($p.ExitCode -eq 2) {
  Write-Warning "找到了设备，但它还没和这台电脑配对，提醒发不进去。$pairHow 配好后不用重装。"
} elseif ($p.ExitCode -ne 0) {
  Write-Warning "没找到设备。先打开设备、放在电脑旁边，配对后再运行：$exe --find`n$pairHow"
}

# 2. 写钩子
$known = @{
  codex       = Join-Path $HomeDir '.codex'
  antigravity = Join-Path $HomeDir '.gemini'
  workbuddy   = Join-Path $HomeDir '.workbuddy'
}
if (-not $Agents) { $Agents = @($known.Keys | Where-Object { Test-Path $known[$_] } | Sort-Object) }
# powershell -File 把 codex,antigravity 当成一整个字符串传进来，这里按逗号或空格拆开
$Agents = @($Agents | ForEach-Object { $_ -split '[,;\s]+' } | Where-Object { $_ } | ForEach-Object { $_.ToLowerInvariant() })
if ($Agents.Count -eq 0) { Write-Warning '没找到 Codex、Antigravity 或 WorkBuddy 的配置文件夹，只装了 BuddyPing。'; return }

foreach ($a in $Agents) {
  switch ($a) {
    'codex' {
      # Codex 用 PowerShell 跑钩子；PermissionRequest = 要你批准，Stop = 一轮结束
      $f = Join-Path $HomeDir '.codex\hooks.json'
      $cfg = Read-JsonFile $f
      if ($null -eq $cfg.PSObject.Properties['description']) {
        $cfg | Add-Member -NotePropertyName description -NotePropertyValue 'agent-done-buddy: StickS3 desk pet chimes when Codex finishes or needs approval (BuddyPing)'
      }
      $cmd = Format-HookCommand $exe 'powershell'
      Set-HookGroup $cfg 'PermissionRequest' ([pscustomobject]@{ matcher = '*'; hooks = @([pscustomobject]@{ type = 'command'; command = "$cmd ask Codex --stdin"; timeout = 10 }) })
      Set-HookGroup $cfg 'Stop' ([pscustomobject]@{ hooks = @([pscustomobject]@{ type = 'command'; command = "$cmd done Codex --stdin"; timeout = 10 }) })
      Write-JsonFile $f $cfg
      Write-Host "Codex：已写入 $f"
      Write-Host '  还要在 Codex 里打开 设置 > Hooks，把这两个钩子设为信任，否则不会运行。'
    }
    'antigravity' {
      # Antigravity（agy 命令行、桌面应用、IDE 共用）：用 cmd 跑，标准输出必须是 JSON，所以加 --json-ok
      $f = Join-Path $HomeDir '.gemini\config\hooks.json'
      $cfg = Read-JsonFile $f
      $cmd = Format-HookCommand $exe 'cmd'
      $set = [pscustomobject]@{ Stop = @([pscustomobject]@{ type = 'command'; command = "$cmd done Antigravity --stdin --json-ok"; timeout = 10 }) }
      if ($cfg.PSObject.Properties['claudebuddy']) { $cfg.claudebuddy = $set } else { $cfg | Add-Member -NotePropertyName claudebuddy -NotePropertyValue $set }
      Write-JsonFile $f $cfg
      Write-Host "Antigravity：已写入 $f"
    }
    'workbuddy' {
      # WorkBuddy 在沙箱里跑钩子：看不到 %LOCALAPPDATA%，钩子结束时会关掉子进程。
      # 所以放一份到 ~\.local\share\claudebuddy，并用 --inline 在钩子里直接发。
      $wbDir = Join-Path $HomeDir '.local\share\claudebuddy'
      New-Item -ItemType Directory -Force $wbDir | Out-Null
      Copy-Item $exe $wbDir -Force
      $dev = Join-Path $BinDir 'device.txt'
      if (Test-Path $dev) { Copy-Item $dev $wbDir -Force }
      $f = Join-Path $HomeDir '.workbuddy\settings.json'
      $cfg = Read-JsonFile $f
      $cmd = Format-HookCommand ((Join-Path $wbDir 'BuddyPing.exe') -replace '\\', '/') 'sh'
      Set-HookGroup $cfg 'Stop' ([pscustomobject]@{ hooks = @([pscustomobject]@{ type = 'command'; command = "$cmd done WorkBuddy --stdin --inline"; timeout = 10 }) })
      Write-JsonFile $f $cfg
      Write-Host "WorkBuddy：已写入 $f（它不需要你批准操作，只有一轮结束会响）"
    }
    default { Write-Warning "不认识的 agent：$a（可选 codex、antigravity、workbuddy）" }
  }
}
Write-Host "`n装好了。让对应的 agent 跑完一轮试试；没响的话看 $BinDir\ping.log。"
