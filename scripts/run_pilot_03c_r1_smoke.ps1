# Operator-runtime helper. Not used by verify.ps1.
# This script may start the local Compose stack on 5434 and must not be treated
# as an isolated test verifier.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "lib\Resolve-InsightPython.ps1")
$Python = Resolve-InsightPython -Root $Root
$Run = Join-Path $Root "data\run"
New-Item -ItemType Directory -Force -Path $Run | Out-Null
Set-Location $Root

function Test-HttpOk($Url) {
    try {
        $r = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 5
        return $r.StatusCode -lt 500
    } catch {
        return $false
    }
}

if (-not (Test-HttpOk "http://127.0.0.1:5434")) {
    docker compose up -d
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

if (-not (Test-HttpOk "http://127.0.0.1:8011/health")) {
    if (-not $env:BGE_M3_PYTHON -or -not $env:BGE_M3_SERVER_DIR) {
        Write-Host "Skipping optional BGE start (set BGE_M3_PYTHON and BGE_M3_SERVER_DIR)."
    } else {
        $bgePid = Join-Path $Run "bge.pid"
        if (-not (Test-Path $bgePid)) {
            $proc = Start-Process -FilePath $env:BGE_M3_PYTHON -ArgumentList @("-m", "uvicorn", "server:app", "--host", "127.0.0.1", "--port", "8011") -WorkingDirectory $env:BGE_M3_SERVER_DIR -WindowStyle Hidden -PassThru
            Set-Content $bgePid $proc.Id
            Write-Host "BGE started ($($proc.Id))"
        }
    }
}

if (-not (Test-HttpOk "http://127.0.0.1:8090/health")) {
    & (Join-Path $Root "scripts\start.ps1")
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Set-Location (Join-Path $Root "backend")
$env:PYTHONPATH = Join-Path $Root "backend"
& $Python -m app.services.smoke.pilot_03c_r1
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Set-Location (Join-Path $Root "frontend")
npm run test:e2e -- --config playwright.real-smoke.config.ts
exit $LASTEXITCODE
