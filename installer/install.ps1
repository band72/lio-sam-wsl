<#
.SYNOPSIS
  Installs LIO-SAM Studio for the current user, without administrator rights: its own Linux system in WSL, a shortcut
  in the Start menu and on the desktop, lio-sam-slam on PATH, and an entry in Settings > Apps to uninstall it.
  Run it again with a newer package to update. Maps and settings in Documents\LIO-SAM are never touched.

.EXAMPLE
  .\install.ps1                                  # the newest .wsl beside this script or in dist\
  .\install.ps1 -Package path\to\lio-sam-studio-....wsl
  .\install.ps1 -Uninstall
#>
param(
  [string]$Package = '',
  [switch]$Uninstall,
  [switch]$Force  # do not ask before deleting files left inside the Linux system
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 3.0

$Here = $PSScriptRoot
$Source = @($Here, (Join-Path $Here '..\launcher')) | Where-Object { Test-Path (Join-Path $_ 'common.ps1') } | Select-Object -First 1
. (Join-Path $Source 'common.ps1')

$Dest = Join-Path $env:LOCALAPPDATA 'Programs\LIO-SAM-Studio'
$DistroDir = Join-Path $Dest 'distro'
$CmdDir = Join-Path $Dest 'cmd'
$Shortcuts = @('Programs', 'Desktop') | ForEach-Object { Join-Path ([Environment]::GetFolderPath($_)) 'LIO-SAM Studio.lnk' }
$UninstallKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\LIO-SAM-Studio'
$PowerShell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'

function Invoke-Wsl {
  & $WslExe @args
  if ($LASTEXITCODE -ne 0) { throw "wsl $($args -join ' ') failed with exit code $LASTEXITCODE" }
}
function Set-UserPathEntry([string]$Dir, [bool]$Present) {
  # Reads and writes the raw value, so that entries such as %USERPROFILE%\bin stay as they are.
  $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Environment', $true)
  try {
    $old = [string]$key.GetValue('Path', '', 'DoNotExpandEnvironmentNames')
    $parts = @($old -split ';' | Where-Object { $_ -and $_.TrimEnd('\') -ne $Dir })
    if ($Present) { $parts += $Dir }
    $new = $parts -join ';'
    if ($new -ne $old) {
      $key.SetValue('Path', $new, 'ExpandString')
      [Environment]::SetEnvironmentVariable('LIO_SAM_REFRESH', $null, 'User')  # tells open programs that PATH changed
    }
  } finally { $key.Close() }
}
function Remove-Distro {
  # Deletes the Linux system, after making sure that it is the one installed here, idle, and holds no files of the user's.
  $folder = Get-DistroFolder
  if (-not $folder) { return }
  if ($folder.TrimEnd('\') -ne $DistroDir) { throw "There is a WSL distro called $DistroName in $folder that this installer did not make. Rename or remove it first." }
  if (-not $Force) {
    $running = & $WslExe -d $DistroName --exec /bin/sh -c "pgrep -f '[l]io_sam_' >/dev/null && echo yes"
    if ($running -contains 'yes') { throw 'LIO-SAM Studio is running; close it first.' }
    $files = @(& $WslExe -d $DistroName --exec /usr/bin/find /home/lio -mindepth 1 -name '.*' -prune -o -type f -print)
    if ($files.Count) {
      Add-Type -AssemblyName System.Windows.Forms
      $list = ($files | Select-Object -First 8) -join "`n"
      $answer = [Windows.Forms.MessageBox]::Show("These files inside LIO-SAM Studio's Linux system will be deleted ($($files.Count) in all):`n`n$list`n`nTo keep them, choose No and copy them from \\wsl.localhost\$DistroName\home\lio. Delete them?",
        'LIO-SAM Studio', 'YesNo', 'Warning', 'Button2')
      if ($answer -ne 'Yes') { throw 'Stopped; nothing was changed.' }
    }
  }
  Invoke-Wsl --unregister $DistroName | Out-Null
}

if ($Uninstall) {
  Remove-Distro
  $Shortcuts | Where-Object { Test-Path $_ } | Remove-Item -Force
  Set-UserPathEntry $CmdDir $false
  if (Test-Path $UninstallKey) { Remove-Item -Recurse -Force $UninstallKey }
  if (Test-Path $Dest) { Remove-Item -Recurse -Force $Dest }
  Write-Host 'LIO-SAM Studio is uninstalled. Documents\LIO-SAM, with your maps and settings, is not touched.'
  return
}

# --- Check the PC and the package before changing anything --------------------------------------------------
$problem = Get-WslProblem
if ($problem) { throw $problem }
if (-not $Package) {
  $newest = Get-ChildItem $Here, (Join-Path $Here '..\dist') -Filter 'lio-sam-studio-*.wsl' -ErrorAction SilentlyContinue |
            Sort-Object LastWriteTime -Descending | Select-Object -First 1
  if (-not $newest) { throw 'No lio-sam-studio-*.wsl beside this script or in dist\. Download it, or pass -Package.' }
  $Package = $newest.FullName
}
$Package = (Resolve-Path -LiteralPath $Package).Path
$name = [IO.Path]::GetFileNameWithoutExtension($Package)
$sumFile = "$Package.sha256"
if (Test-Path -LiteralPath $sumFile) {
  Write-Host 'Checking the download'
  $expected = ((Get-Content -LiteralPath $sumFile -TotalCount 1) -split '\s+')[0]
  if ((Get-FileHash -LiteralPath $Package -Algorithm SHA256).Hash -ne $expected) { throw "$Package is damaged: its checksum is wrong. Download it again." }
} else {
  Write-Warning "$sumFile is missing, so the download cannot be checked."
}
$drive = Get-PSDrive ([IO.Path]::GetPathRoot($env:LOCALAPPDATA).Substring(0, 1))
if ($drive.Free -lt 10GB) { throw "LIO-SAM Studio needs 10 GB free on drive $($drive.Name):, which has $([math]::Round($drive.Free / 1GB, 1)) GB." }

# --- The Linux system ------------------------------------------------------------------------------------------
Write-Host "Installing $name (a few minutes)"
Remove-Distro
New-Item -ItemType Directory -Force $Dest, $DistroDir, $CmdDir | Out-Null
Invoke-Wsl --import $DistroName $DistroDir $Package --version 2 | Out-Null

# --- The launcher ------------------------------------------------------------------------------------------------
Copy-Item (Join-Path $Source 'common.ps1'), (Join-Path $Source 'launch.ps1'), (Join-Path $Source 'lio-sam-slam.ps1'), (Join-Path $Source 'lio-sam-studio.ico') $Dest -Force
Copy-Item $PSCommandPath (Join-Path $Dest 'install.ps1') -Force  # for the uninstall entry
Set-Content -Path (Join-Path $CmdDir 'lio-sam-slam.cmd') -Encoding ASCII -Value "@`"$PowerShell`" -NoProfile -ExecutionPolicy Bypass -File `"%~dp0..\lio-sam-slam.ps1`" %*"
Set-UserPathEntry $CmdDir $true
$shell = New-Object -ComObject WScript.Shell
foreach ($path in $Shortcuts) {
  $lnk = $shell.CreateShortcut($path)
  $lnk.TargetPath = $PowerShell
  $lnk.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$Dest\launch.ps1`""
  $lnk.WindowStyle = 7  # minimized, so the console does not flash up
  $lnk.WorkingDirectory = $Dest
  $lnk.Description = 'Turn a lidar and IMU recording into a 3D map'
  $lnk.IconLocation = "$Dest\lio-sam-studio.ico,0"
  $lnk.Save()
}

# --- Settings > Apps -------------------------------------------------------------------------------------------
New-Item -Force $UninstallKey | Out-Null
$values = @{
  DisplayName     = 'LIO-SAM Studio (WSL)'
  DisplayVersion  = $name -replace '^lio-sam-studio-', ''
  Publisher       = 'lio-sam-wsl'
  InstallLocation = $Dest
  DisplayIcon     = "$Dest\lio-sam-studio.ico"
  UninstallString = "`"$PowerShell`" -NoProfile -ExecutionPolicy Bypass -File `"$Dest\install.ps1`" -Uninstall"
  URLInfoAbout    = 'https://github.com/band72/lio-sam-wsl'
}
foreach ($k in $values.Keys) { New-ItemProperty -Path $UninstallKey -Name $k -Value $values[$k] -PropertyType String -Force | Out-Null }
$size = [int]((Get-ChildItem $Dest -Recurse -File | Measure-Object Length -Sum).Sum / 1KB)
foreach ($v in @{ NoModify = 1; NoRepair = 1; EstimatedSize = $size }.GetEnumerator()) {
  New-ItemProperty -Path $UninstallKey -Name $v.Key -Value $v.Value -PropertyType DWord -Force | Out-Null
}

Write-Host "Installed in $Dest"
Write-Host '  LIO-SAM Studio: Start menu and desktop'
Write-Host '  lio-sam-slam: in new terminals (it is on your PATH)'
Write-Host "  Maps and settings: $(Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'LIO-SAM')"
Write-Host '  Uninstall: Settings > Apps > LIO-SAM Studio'
