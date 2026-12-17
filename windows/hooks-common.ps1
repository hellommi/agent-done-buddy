# Shared by install.ps1 and uninstall.ps1 (Windows PowerShell 5.1 compatible).

function Read-JsonFile([string]$Path) {
  if (-not (Test-Path $Path)) { return [pscustomobject]@{} }
  $text = Get-Content -LiteralPath $Path -Raw -Encoding UTF8
  if ([string]::IsNullOrWhiteSpace($text)) { return [pscustomobject]@{} }
  return ($text | ConvertFrom-Json)
}

# Backs the old file up as <name>.bak-<date-time>, then writes UTF-8 without BOM.
function Write-JsonFile([string]$Path, $Object) {
  $dir = Split-Path $Path -Parent
  New-Item -ItemType Directory -Force $dir | Out-Null
  if (Test-Path $Path) { Copy-Item -LiteralPath $Path ("$Path.bak-" + (Get-Date -Format 'yyyyMMdd-HHmmss')) -Force }
  $json = $Object | ConvertTo-Json -Depth 20
  [IO.File]::WriteAllText($Path, $json, (New-Object Text.UTF8Encoding $false))
}

# A path the hook runner can start. Paths without spaces go in as they are;
# otherwise the 8.3 short path, or quoting that suits the runner's shell.
function Format-HookCommand([string]$Exe, [string]$Shell) {
  if ($Exe -notmatch '\s') { return $Exe }
  try {
    $short = (New-Object -ComObject Scripting.FileSystemObject).GetFile($Exe).ShortPath
    if ($short -and $short -notmatch '\s') { return ($(if ($Exe -match '/') { $short -replace '\\', '/' } else { $short })) }
  } catch { }
  if ($Shell -eq 'powershell') { return "& '$Exe'" }
  return "`"$Exe`""
}

# True for a hook group this project wrote. The command names BuddyPing.exe
# either in full or, when the path has spaces, as an 8.3 short name such as
# BUDDYP~1.EXE (-match ignores case).
function Test-BuddyGroup($Group) {
  foreach ($h in @($Group.hooks)) { if ($h -and ([string]$h.command) -match 'BuddyPing|BUDDYP~\d+\.EXE') { return $true } }
  return $false
}

# Replaces this project's entry under hooks.<Event> (if any) with $Group,
# leaving every other hook as it was.
function Set-HookGroup($Config, [string]$Event, $Group) {
  if (-not $Config.PSObject.Properties['hooks'] -or $null -eq $Config.hooks) {
    $Config | Add-Member -NotePropertyName hooks -NotePropertyValue ([pscustomobject]@{}) -Force
  }
  $keep = @()
  if ($Config.hooks.PSObject.Properties[$Event]) { $keep = @(@($Config.hooks.$Event) | Where-Object { $_ -and -not (Test-BuddyGroup $_) }) }
  $list = @($keep) + @($Group)
  if ($Config.hooks.PSObject.Properties[$Event]) { $Config.hooks.$Event = $list }
  else { $Config.hooks | Add-Member -NotePropertyName $Event -NotePropertyValue $list }
}

# Removes this project's entries from every hooks.<Event>; returns how many.
function Remove-BuddyGroups($Config) {
  $n = 0
  if (-not $Config.PSObject.Properties['hooks'] -or $null -eq $Config.hooks) { return 0 }
  foreach ($prop in @($Config.hooks.PSObject.Properties)) {
    $all = @($prop.Value)
    $keep = @($all | Where-Object { $_ -and -not (Test-BuddyGroup $_) })
    $n += $all.Count - $keep.Count
    if ($keep.Count -eq 0) { $Config.hooks.PSObject.Properties.Remove($prop.Name) }
    else { $Config.hooks.($prop.Name) = $keep }
  }
  return $n
}
