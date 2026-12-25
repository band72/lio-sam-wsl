# Runs lio-sam-slam in the LIO-SAM Studio distro, with Windows paths. Called by lio-sam-slam.cmd.
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'common.ps1')
$problem = Get-WslProblem
if ($problem) { [Console]::Error.WriteLine($problem); exit 1 }
[void](Set-LioSamHome)
$converted = @($args | ForEach-Object { ConvertTo-WslPath "$_" })
$ErrorActionPreference = 'Continue'
& $WslExe -d $DistroName --exec /usr/local/bin/lio-sam-slam @converted
exit $LASTEXITCODE
