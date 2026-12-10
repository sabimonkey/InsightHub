# Operator-runtime helper. Not used by verify.ps1.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "lib\Resolve-InsightPython.ps1")
$Python = Resolve-InsightPython -Root $Root
Set-Location (Join-Path $Root "backend")
$env:PYTHONPATH = Join-Path $Root "backend"
& $Python -m app.services.benchmark.pilot_03b_r1.runner @args
