# Tests the launcher's and installer's logic that needs no WSL.   usage: powershell -File tests\test-windows.ps1
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 3.0
$root = Split-Path -Parent $PSScriptRoot
. (Join-Path $root 'launcher\common.ps1')
$script:failed = 0
function Assert-Equal($Actual, $Expected, [string]$What) {
  if ("$Actual" -ceq "$Expected") { Write-Host "ok      $What" } else { $script:failed++; Write-Host "FAILED  $What`: got '$Actual', expected '$Expected'" }
}

foreach ($file in Get-ChildItem $root -Recurse -Filter *.ps1 | Where-Object FullName -NotMatch '\\(upstream|build|dist)\\') {
  $errors = $null
  [void][Management.Automation.Language.Parser]::ParseFile($file.FullName, [ref]$null, [ref]$errors)
  Assert-Equal @($errors).Count 0 "$($file.Name) parses"
}

Assert-Equal (ConvertTo-WslPath 'C:\data\my bag') '/mnt/c/data/my bag' 'drive path with a space'
Assert-Equal (ConvertTo-WslPath 'd:/data/bag') '/mnt/d/data/bag' 'drive path with forward slashes'
Assert-Equal (ConvertTo-WslPath 'sub\bag') 'sub/bag' 'relative path'
Assert-Equal (ConvertTo-WslPath '--rate') '--rate' 'option'
Assert-Equal (ConvertTo-WslPath '0.4') '0.4' 'number'
Assert-Equal (ConvertTo-WslPath '\\wsl.localhost\LIO-SAM-Studio\home\lio\bag') '/home/lio/bag' 'path inside the distro'
$refused = $false; try { [void](ConvertTo-WslPath '\\server\share\bag') } catch { $refused = $true }
Assert-Equal $refused $true 'network path is refused'

Assert-Equal (Read-WslVersion @('WSL version: 2.6.3.0', 'Kernel version: 6.6.87.2-1')) '2.6.3.0' 'WSL version'
Assert-Equal (Read-WslVersion @('WSL-Version: 2.4.8')) '2.4.8' 'WSL version, German, three parts'
Assert-Equal (Read-WslVersion @('Invalid command line option')) '' 'WSL without --version'

$before = $env:WSLENV
$env:WSLENV = 'FOO/u'; 1..2 | ForEach-Object { [void](Set-LioSamHome $env:TEMP) }
Assert-Equal $env:WSLENV 'FOO/u:LIO_SAM_HOME/p' 'WSLENV keeps its other entries and is not extended twice'
$env:WSLENV = $before

if ($script:failed) { Write-Host "$script:failed failed"; exit 1 }
Write-Host 'all passed'
