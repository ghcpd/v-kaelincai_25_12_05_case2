param()
Set-StrictMode -Version Latest

$root = Split-Path -Path $MyInvocation.MyCommand.Path -Parent
Push-Location $root

if (-not (Test-Path -Path logs)) { New-Item -Path logs -ItemType Directory | Out-Null }
if (-not (Test-Path -Path results)) { New-Item -Path results -ItemType Directory | Out-Null }

python -m pytest tests -q | Tee-Object -FilePath results\test_summary.txt

Write-Host "Saved summary to results\test_summary.txt"

Pop-Location
