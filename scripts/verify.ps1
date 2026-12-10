$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "lib\Resolve-InsightPython.ps1")
. (Join-Path $PSScriptRoot "lib\TestIsolation.ps1")
$Python = Resolve-InsightPython -Root $Root
$failed = $false

function Invoke-Required {
    param(
        [string]$Name,
        [scriptblock]$Action
    )
    Write-Host ""
    Write-Host "== $Name =="
    & $Action
    if ($LASTEXITCODE -ne 0) {
        Write-Host "FAIL: $Name (exit $LASTEXITCODE)"
        $script:failed = $true
    } else {
        Write-Host "PASS: $Name"
    }
}

# Isolated test Postgres/Redis only. Never probe 5434/6380 or fall back to .env.
Ensure-InsightTestCompose -Root $Root
if (-not $env:TEST_DATABASE_URL) {
    $env:TEST_DATABASE_URL = "postgresql+psycopg://insighthub_test:pytest-only-not-a-secret@127.0.0.1:25432/insighthub_test"
}
if (-not $env:TEST_REDIS_URL) {
    $env:TEST_REDIS_URL = "redis://127.0.0.1:26379/0"
}
Assert-IsolatedTestDatabaseUrl -Url $env:TEST_DATABASE_URL
Assert-IsolatedTestRedisUrl -Url $env:TEST_REDIS_URL
$env:DATABASE_URL = $env:TEST_DATABASE_URL
$env:REDIS_URL = $env:TEST_REDIS_URL
$env:INSIGHTHUB_REQUIRE_TEST_DATABASE = "1"
$env:INSIGHTHUB_SYSTEM_SCOPE = "AUTOMATION_TEST"

Write-Host "Using isolated TEST_DATABASE_URL database=$(Get-PostgresDatabaseName -Url $env:TEST_DATABASE_URL)"
Write-Host "Using isolated TEST_REDIS_URL (operator Redis on 6380 is not used)"

Invoke-Required "alembic upgrade head (TEST_DATABASE_URL only)" {
    Set-Location (Join-Path $Root "backend")
    & $Python (Join-Path $Root "scripts\bootstrap_release_db.py")
}

Invoke-Required "alembic current (TEST_DATABASE_URL only)" {
    Set-Location (Join-Path $Root "backend")
    & $Python -m alembic current
}

Invoke-Required "pytest" {
    Set-Location (Join-Path $Root "backend")
    $pytestTemp = Join-Path $Root (".tmp_verify_pytest_" + [guid]::NewGuid().ToString("N"))
    $resolvedRoot = [System.IO.Path]::GetFullPath($Root).TrimEnd('\') + '\'
    $resolvedTemp = [System.IO.Path]::GetFullPath($pytestTemp)
    try {
        & $Python -m pytest --basetemp $resolvedTemp -p no:cacheprovider
        $pytestExit = $LASTEXITCODE
    } finally {
        if ((Test-Path -LiteralPath $resolvedTemp) -and $resolvedTemp.StartsWith($resolvedRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
            Remove-Item -LiteralPath $resolvedTemp -Recurse -Force
        }
    }
    $LASTEXITCODE = $pytestExit
}

Invoke-Required "frontend unit tests" {
    Set-Location (Join-Path $Root "frontend")
    npm run test
}

Invoke-Required "frontend lint" {
    Set-Location (Join-Path $Root "frontend")
    npm run lint
}

Invoke-Required "frontend build" {
    Set-Location (Join-Path $Root "frontend")
    npm run build
}

function Get-FreeTcpPort {
    $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, 0)
    try {
        $listener.Start()
        return ([System.Net.IPEndPoint]$listener.LocalEndpoint).Port
    } finally {
        $listener.Stop()
    }
}

function Stop-PlaywrightServers {
    param(
        [object[]]$Output,
        [datetime]$StartedAt
    )
    $processIds = [System.Collections.Generic.HashSet[int]]::new()
    foreach ($line in $Output) {
        $value = [string]$line
        if ($value -match 'Started server process \[(\d+)\]') {
            [void]$processIds.Add([int]$Matches[1])
        }
        if ($value -match '\[WebServer\].*\(node:(\d+)\)') {
            [void]$processIds.Add([int]$Matches[1])
        }
    }
    foreach ($processId in $processIds) {
        $process = Get-Process -Id $processId -ErrorAction SilentlyContinue
        if ($process -and $process.ProcessName -in @('python', 'node') -and $process.StartTime -ge $StartedAt) {
            Write-Host "Stopping isolated Playwright server pid $processId"
            Stop-Process -Id $processId -Force -ErrorAction SilentlyContinue
        }
    }
}

Invoke-Required "playwright" {
    Set-Location (Join-Path $Root "frontend")
    $env:INSIGHTHUB_E2E_API_PORT = [string](Get-FreeTcpPort)
    $env:INSIGHTHUB_E2E_FRONTEND_PORT = [string](Get-FreeTcpPort)
    $playwrightStartedAt = Get-Date
    $playwrightOutput = [System.Collections.Generic.List[object]]::new()
    $playwrightExpectedTests = 0
    $playwrightCompletedTests = 0
    try {
        npm run test:e2e 2>&1 | ForEach-Object {
            $line = $_
            [void]$playwrightOutput.Add($line)
            Write-Output $line
            if ([string]$line -match 'Running (\d+) tests? using') {
                $playwrightExpectedTests = [int]$Matches[1]
            }
            if ([string]$line -match '^\s*(ok|x|-)\s+\d+\s+e2e\\') {
                $playwrightCompletedTests += 1
            }
            if ($playwrightExpectedTests -gt 0 -and $playwrightCompletedTests -ge $playwrightExpectedTests) {
                Stop-PlaywrightServers -Output $playwrightOutput.ToArray() -StartedAt $playwrightStartedAt
            }
        }
        $playwrightExit = $LASTEXITCODE
    } finally {
        Stop-PlaywrightServers -Output $playwrightOutput -StartedAt $playwrightStartedAt
        Remove-Item Env:INSIGHTHUB_E2E_API_PORT -ErrorAction SilentlyContinue
        Remove-Item Env:INSIGHTHUB_E2E_FRONTEND_PORT -ErrorAction SilentlyContinue
    }
    $LASTEXITCODE = $playwrightExit
}

Invoke-Required "docker compose config" {
    Set-Location $Root
    $previous = @{}
    foreach ($name in @("POSTGRES_PASSWORD", "COMPOSE_PROJECT_NAME", "WEB_PORT", "POSTGRES_HOST_PORT", "REDIS_HOST_PORT")) {
        $previous[$name] = [Environment]::GetEnvironmentVariable($name, "Process")
    }
    try {
        $env:POSTGRES_PASSWORD = "verify-config-only-not-for-runtime"
        $env:COMPOSE_PROJECT_NAME = "insighthub_verify_config_check"
        $env:WEB_PORT = "18080"
        $env:POSTGRES_HOST_PORT = "15434"
        $env:REDIS_HOST_PORT = "16380"
        docker compose config --quiet
        $composeExit = $LASTEXITCODE
        if ($composeExit -eq 0) {
            docker compose -f compose.release.yaml config --quiet
            $composeExit = $LASTEXITCODE
        }
        if ($composeExit -eq 0) {
            docker compose -p insighthub_pytest -f compose.test.yaml config --quiet
            $composeExit = $LASTEXITCODE
        }
    } finally {
        foreach ($name in $previous.Keys) {
            if ($null -eq $previous[$name]) {
                Remove-Item "Env:$name" -ErrorAction SilentlyContinue
            } else {
                [Environment]::SetEnvironmentVariable($name, $previous[$name], "Process")
            }
        }
    }
    $LASTEXITCODE = $composeExit
}

Write-Host ""
Write-Host "SKIP: storage audit and data audit (operator database and user storage are never used by verify.ps1)"

Invoke-Required "secret scan (git tracked files, no secret plaintext)" {
    Set-Location $Root
    & $Python (Join-Path $Root "scripts\scan_public_tree.py")
}

Invoke-Required "gitleaks git history" {
    Set-Location $Root
    $gitleaks = Get-Command gitleaks -ErrorAction SilentlyContinue
    if ($gitleaks) {
        & gitleaks detect --source $Root --log-opts="--all" --no-banner --redact
    } else {
        docker run --rm -v "${Root}:/repo" zricethezav/gitleaks:latest detect --source /repo --log-opts="--all" --no-banner --redact
    }
}

if ($failed) {
    Write-Host ""
    Write-Host "verify.ps1 failed"
    exit 1
}

Write-Host ""
Write-Host "verify.ps1 passed"
exit 0
