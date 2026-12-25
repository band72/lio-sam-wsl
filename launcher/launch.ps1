<#
.SYNOPSIS
  Opens LIO-SAM Studio: the target of the Start menu and desktop shortcuts. Problems are shown in a message box.
#>
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 3.0
. (Join-Path $PSScriptRoot 'common.ps1')
Add-Type -AssemblyName System.Windows.Forms

function Show-Problem([string]$Text) {
  [void][Windows.Forms.MessageBox]::Show($Text, 'LIO-SAM Studio', 'OK', 'Error')
  exit 1
}

try {
  $problem = Get-WslProblem
  if ($problem) { Show-Problem $problem }
  if (-not (Get-DistroFolder)) { Show-Problem "LIO-SAM Studio's Linux system ($DistroName) is missing. Install LIO-SAM Studio again." }
  [void](Set-LioSamHome)

  $output = & $WslExe -d $DistroName --exec /bin/sh -c 'test -S /tmp/.X11-unix/X0 || echo no-display'
  if ($LASTEXITCODE -ne 0) {
    Show-Problem "WSL could not start.`n`n$($output -join "`n")`n`nIf this mentions virtualization, turn it on in the PC's BIOS/UEFI settings."
  }
  if ($output -contains 'no-display') {
    Show-Problem "WSL cannot show windows on this PC (WSLg is off).`n`nRemove guiApplications=false from $env:USERPROFILE\.wslconfig if it is there, then run`n    wsl --update`n    wsl --shutdown"
  }

  $app = Start-Process $WslExe -ArgumentList "-d $DistroName --cd ~ --exec /usr/local/bin/lio-sam-studio" -WindowStyle Hidden -PassThru
  [void]$app.Handle  # so that ExitCode is available
  if ($app.WaitForExit(15000) -and $app.ExitCode -ne 0) {
    $log = & $WslExe -d $DistroName --exec /bin/sh -c 'tail -n 15 ~/.local/state/lio-sam-studio/studio.log'
    Show-Problem "LIO-SAM Studio stopped.`n`n$($log -join "`n")"
  }
} catch {
  Show-Problem "LIO-SAM Studio could not start.`n`n$_"
}
