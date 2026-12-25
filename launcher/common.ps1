# Shared by the installer and the launcher. Windows PowerShell 5.1, so nothing needs installing.
$DistroName = 'LIO-SAM-Studio'
$MinWslVersion = [version]'2.4.8'
$MinWindowsBuild = 19045  # Windows 10 22H2
$WslExe = Join-Path $env:SystemRoot 'System32\wsl.exe'
$env:WSL_UTF8 = '1'  # wsl.exe's own messages in UTF-8 instead of UTF-16

function ConvertTo-WslPath([string]$Argument) {
  # C:\data\a b -> /mnt/c/data/a b; \\wsl.localhost\LIO-SAM-Studio\x -> /x; anything else is left as it is, except that
  # a relative path gets forward slashes.
  if ($Argument -match '^([A-Za-z]):[\\/](.*)$') { return "/mnt/$($Matches[1].ToLowerInvariant())/$($Matches[2] -replace '\\', '/')" }
  if ($Argument -match "^\\\\wsl(\.localhost|\$)\\$([regex]::Escape($DistroName))(\\.*)?$") {
    if ($Matches[2]) { return $Matches[2] -replace '\\', '/' } else { return '/' }
  }
  if ($Argument.StartsWith('\\')) { throw "Network folders cannot be used directly: $Argument. Map it to a drive letter or copy it to this PC." }
  return $Argument -replace '\\', '/'
}

function Read-WslVersion([string[]]$Output) {
  # The first version number in `wsl --version`; the words around it depend on Windows' language.
  foreach ($line in $Output) { if ($line -match '(\d+\.\d+\.\d+(\.\d+)?)') { return [version]$Matches[1] } }
  return $null
}

function Get-WslVersion {
  if (-not (Test-Path $WslExe)) { return $null }
  $output = & $WslExe --version
  if ($LASTEXITCODE -ne 0) { return $null }  # the old WSL that is part of Windows has no --version
  return Read-WslVersion $output
}

function Get-DistroFolder {
  # Where this user's LIO-SAM-Studio distro is stored, or nothing if there is none.
  Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss\*' -ErrorAction SilentlyContinue |
    Where-Object { $_.PSObject.Properties['DistributionName'] -and $_.DistributionName -eq $DistroName } |
    Select-Object -First 1 | ForEach-Object { $_.BasePath -replace '^\\\\\?\\', '' }
}

function Get-WslProblem {
  # What keeps LIO-SAM from running on this PC, in words for its user, or nothing.
  $build = [Environment]::OSVersion.Version.Build
  if ($build -lt $MinWindowsBuild) { return "LIO-SAM Studio needs Windows 11, or Windows 10 22H2. This is build $build." }
  $version = Get-WslVersion
  if (-not $version) { return "The Windows Subsystem for Linux (WSL) is not installed or is too old.`n`nOpen a terminal as administrator, run`n    wsl --install --no-distribution`nand restart the PC." }
  if ($version -lt $MinWslVersion) { return "WSL $version is too old; LIO-SAM Studio needs $MinWslVersion or later.`n`nIn a terminal, run`n    wsl --update" }
}

function Set-LioSamHome([string]$lioSamHome = (Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'LIO-SAM')) {
  # Documents\LIO-SAM, passed to Linux as a path there. Outside the distro, so maps survive updates and uninstalling.
  New-Item -ItemType Directory -Force $lioSamHome | Out-Null
  $env:LIO_SAM_HOME = $lioSamHome
  if ("$env:WSLENV" -notmatch '(^|:)LIO_SAM_HOME') { $env:WSLENV = (@("$env:WSLENV", 'LIO_SAM_HOME/p') | Where-Object { $_ }) -join ':' }
  return $lioSamHome
}
