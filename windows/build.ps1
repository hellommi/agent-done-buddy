# Compiles BuddyPing.cs with the C# compiler that ships with Windows
# (.NET Framework 4.x), so no SDK is needed, and puts BuddyPing.exe in
# -OutDir (default %LOCALAPPDATA%\claudebuddy, where the hooks call it).
# System.Web.Extensions, for the JSON parser, comes from csc's default csc.rsp.
param([string]$OutDir = (Join-Path $env:LOCALAPPDATA 'claudebuddy'))
$ErrorActionPreference = 'Stop'
# PowerShell 7 runs on .NET (Core), which has no csc.exe and different
# reference assemblies: hand the build to Windows PowerShell 5.1.
if ($PSVersionTable.PSEdition -eq 'Core') {
  & (Join-Path $env:WINDIR 'System32\WindowsPowerShell\v1.0\powershell.exe') -NoProfile -ExecutionPolicy Bypass -File $PSCommandPath -OutDir $OutDir
  if ($LASTEXITCODE -ne 0) { throw "build failed ($LASTEXITCODE)" }
  return
}
$src = Join-Path $PSScriptRoot 'BuddyPing.cs'
New-Item -ItemType Directory -Force $OutDir | Out-Null
$csc = Join-Path ([Runtime.InteropServices.RuntimeEnvironment]::GetRuntimeDirectory()) 'csc.exe'
$refs = @(
  [Reflection.Assembly]::Load('System.Runtime, Version=4.0.0.0, Culture=neutral, PublicKeyToken=b03f5f7f11d50a3a').Location,
  [Reflection.Assembly]::Load('System.Runtime.WindowsRuntime, Version=4.0.0.0, Culture=neutral, PublicKeyToken=b77a5c561934e089').Location,
  [Reflection.Assembly]::Load('System.Runtime.InteropServices.WindowsRuntime, Version=4.0.0.0, Culture=neutral, PublicKeyToken=b03f5f7f11d50a3a').Location
) + (Get-ChildItem "$env:WINDIR\System32\WinMetadata\*.winmd").FullName
$exe = Join-Path $OutDir 'BuddyPing.exe'
# winexe: no console window flashes when a hook starts it.
$cscArgs = @('/nologo', '/target:winexe', '/platform:x64', '/optimize+', "/out:$exe") +
           ($refs | ForEach-Object { "/r:$_" }) + @($src)
& $csc @cscArgs
if ($LASTEXITCODE -ne 0) { throw "csc failed ($LASTEXITCODE)" }
"built: $exe"
