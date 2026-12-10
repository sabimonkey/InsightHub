param(
    [Parameter(Position = 0)]
    [ValidateSet("start", "stop", "restart", "status", "doctor")]
    [string]$Action = "start",
    [switch]$NoBrowser,
    [switch]$IncludeBgeOnStop,
    [switch]$StopComposeOnStop
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "runtime\RuntimeLib.ps1")
$Paths = Get-InsightPaths -Root $Root -RequirePython:($Action -ne "stop")
$script:LifecycleFailed = $false

function Get-ManifestHashtable {
    if (-not (Test-Path $Paths.Manifest)) {
        return @{ version = 1; project_root = $Paths.Root; services = @{} }
    }
    $json = Get-Content $Paths.Manifest -Raw | ConvertFrom-Json
    $services = @{}
    if ($json.services) {
        foreach ($prop in $json.services.PSObject.Properties) {
            $services[$prop.Name] = @{
                service = $prop.Value.service
                pid = [int]$prop.Value.pid
                started_at = $prop.Value.started_at
                command_identity = $prop.Value.command_identity
                project_root = $prop.Value.project_root
                port = $prop.Value.port
                owned_by_launcher = [bool]$prop.Value.owned_by_launcher
                creation_time = $prop.Value.creation_time
            }
        }
    }
    return @{ version = 1; project_root = $Paths.Root; services = $services }
}

function Save-ManifestHashtable {
    param($Manifest)
    New-Item -ItemType Directory -Force -Path $Paths.RunDir | Out-Null
    $Manifest | ConvertTo-Json -Depth 8 | Set-Content -Path $Paths.Manifest -Encoding UTF8
}

function Register-ManagedProcess {
    param([string]$Name, [System.Diagnostics.Process]$Process, [string]$CommandIdentity, [int]$Port = 0)
    $meta = Get-ProcessCommandLine -ProcessId $Process.Id
    $creationTime = if ($meta -and $meta.CreationDate) {
        $meta.CreationDate
    } else {
        # Preserve an ownership timestamp when Windows denies command-line
        # inspection. Test-ManagedIdentity uses it only alongside an exact
        # project root and port-listener PID check for API/frontend services.
        $Process.StartTime.ToUniversalTime().ToString("o")
    }
    $Manifest = Get-ManifestHashtable
    $Manifest.services[$Name] = @{
        service = $Name
        pid = $Process.Id
        started_at = (Get-Date).ToUniversalTime().ToString("o")
        command_identity = $CommandIdentity
        project_root = $Paths.Root
        port = if ($Port -gt 0) { $Port } else { $null }
        owned_by_launcher = $true
        creation_time = $creationTime
    }
    Save-ManifestHashtable $Manifest
}

function Start-InsightComponent {
    param(
        [string]$Name,
        [string]$File,
        [string[]]$ArgumentList,
        [string]$WorkDir,
        [string]$Identity,
        [int]$Port = 0,
        [scriptblock]$HealthyTest
    )
    $Manifest = Get-ManifestHashtable
    $record = $Manifest.services[$Name]
    if ($record -and (Test-ManagedIdentity -Record $record -ProjectRoot $Paths.Root)) {
        Write-RuntimeLog "$Name REUSE managed pid $($record.pid)" $Paths
        return "REUSE"
    }
    if ($Port -gt 0) {
        $pidOnPort = Get-ListeningPid -Port $Port
        if ($pidOnPort -and (& $HealthyTest)) {
            Write-RuntimeLog "$Name REUSE external pid $pidOnPort on port $Port" $Paths
            return "REUSE"
        }
        if ($pidOnPort) {
            throw "PORT_CONFLICT: $Name port $Port held by pid $pidOnPort"
        }
    }
    if ($Name -eq "worker" -and (Test-WorkerDetected -Python $Paths.Python -Backend $Paths.Backend)) {
        Write-RuntimeLog "worker REUSE (RQ registry)" $Paths
        return "REUSE"
    }
    New-Item -ItemType Directory -Force -Path $Paths.RunDir | Out-Null
    $stdout = Join-Path $Paths.RunDir "$Name.log"
    $stderr = Join-Path $Paths.RunDir "$Name.err.log"
    $proc = Start-Process -FilePath $File -ArgumentList $ArgumentList -WorkingDirectory $WorkDir -WindowStyle Hidden `
        -RedirectStandardOutput $stdout `
        -RedirectStandardError $stderr -PassThru
    Start-Sleep -Milliseconds 600
    if ($proc.HasExited) {
        $tail = Get-ServiceLogTail -Paths $Paths -Name $Name
        throw "$Name exited immediately after start (exit $($proc.ExitCode)). Logs:`r`n$tail"
    }
    Register-ManagedProcess -Name $Name -Process $proc -CommandIdentity $Identity -Port $Port
    if ($Port -gt 0) {
        $deadline = (Get-Date).AddSeconds(20)
        while ((Get-Date) -lt $deadline) {
            $listener = Get-ListeningPid -Port $Port
            if ($listener) {
                $listenerProc = Get-Process -Id $listener -ErrorAction SilentlyContinue
                if ($listenerProc) {
                    Register-ManagedProcess -Name $Name -Process $listenerProc -CommandIdentity $Identity -Port $Port
                }
                break
            }
            if ($proc.HasExited) { break }
            Start-Sleep -Milliseconds 500
        }
    }
    Write-RuntimeLog "$Name STARTED pid $($proc.Id)" $Paths
    return "STARTED"
}

function Wait-ComponentReady {
    param(
        [string]$Name,
        [scriptblock]$HealthyTest,
        [int]$TimeoutSec,
        [int]$IntervalMs = 2000
    )
    if (Wait-UntilTrue -Test $HealthyTest -TimeoutSec $TimeoutSec -IntervalMs $IntervalMs) {
        return
    }
    $tail = Get-ServiceLogTail -Paths $Paths -Name $Name
    throw "$Name did not become healthy within ${TimeoutSec}s. Logs under $($Paths.RunDir):`r`n$tail"
}

function Test-BgePythonDistinct {
    if (-not $Paths.BgePython -or -not $Paths.Python) { return }
    if (-not (Test-Path -LiteralPath $Paths.BgePython -PathType Leaf)) { return }
    if (-not (Test-Path -LiteralPath $Paths.Python -PathType Leaf)) { return }
    $bgeFull = [System.IO.Path]::GetFullPath($Paths.BgePython)
    $hubFull = [System.IO.Path]::GetFullPath($Paths.Python)
    if ($bgeFull -ieq $hubFull) {
        throw "BGE_M3_PYTHON must not be the InsightHub interpreter: $hubFull"
    }
}

function Get-InfraStates {
    $engineReady = Test-DockerEngineReady
    $pg = "FAILED"
    $rd = "FAILED"
    if (Test-TcpPort -Port 5434) {
        $pgInfo = Get-ContainerHealth -ContainerName "insighthub-postgres"
        if (-not $pgInfo.exists) {
            $pg = "READY"
        } elseif ($pgInfo.running -and $pgInfo.health -notin @("unhealthy", "starting")) {
            $pg = "READY"
        } else {
            $pg = "FAILED"
        }
    }
    if (Test-TcpPort -Port 6380) {
        $rdInfo = Get-ContainerHealth -ContainerName "insighthub-redis"
        if (-not $rdInfo.exists) {
            $rd = "READY"
        } elseif ($rdInfo.running -and $rdInfo.health -notin @("unhealthy", "starting")) {
            $rd = "READY"
        } else {
            $rd = "FAILED"
        }
    }
    $engine = "FAILED"
    if ($engineReady) {
        $engine = "READY"
    } elseif ($pg -eq "READY" -and $rd -eq "READY") {
        $engine = "READY"
        Write-RuntimeLog "Docker Engine inspect failed; PostgreSQL/Redis ports are reachable so infra is treated as READY" $Paths
    }
    return @{ Engine = $engine; Postgres = $pg; Redis = $rd }
}

function Start-Infrastructure {
    if (Test-DockerEngineReady) {
        $pgInfo = Get-ContainerHealth -ContainerName "insighthub-postgres"
        $rdInfo = Get-ContainerHealth -ContainerName "insighthub-redis"
        $containersKnown = $pgInfo.exists -or $rdInfo.exists
        if ($containersKnown) {
            $pgOk = $pgInfo.running -and $pgInfo.health -notin @("unhealthy", "starting")
            $rdOk = $rdInfo.running -and $rdInfo.health -notin @("unhealthy", "starting")
            if ($pgOk -and $rdOk -and (Test-TcpPort -Port 5434) -and (Test-TcpPort -Port 6380)) {
                Write-RuntimeLog "PostgreSQL/Redis REUSE InsightHub containers" $Paths
                return
            }
            Write-RuntimeLog "InsightHub Compose containers need start (postgres running=$($pgInfo.running)/$($pgInfo.health), redis running=$($rdInfo.running)/$($rdInfo.health))" $Paths
            Ensure-ComposeServices -Paths $Paths
            return
        }
    }
    $pgTcp = Test-TcpPort -Port 5434
    $rdTcp = Test-TcpPort -Port 6380
    if ($pgTcp -and $rdTcp) {
        Write-RuntimeLog "PostgreSQL/Redis REUSE (ports already ready; named containers not found)" $Paths
        return
    }
    if (-not (Ensure-DockerEngine -Paths $Paths)) { throw "DOCKER_ENGINE_UNAVAILABLE" }
    Ensure-ComposeServices -Paths $Paths
}

function Start-BgeService {
    if (Test-BgeHealthy) {
        Write-RuntimeLog "BGE REUSE" $Paths
        return "REUSE"
    }
    if (-not $Paths.BgePython -or -not $Paths.BgeScript) {
        Write-RuntimeLog "BGE SKIP (optional; set BGE_M3_PYTHON and BGE_M3_SERVER_SCRIPT to enable)" $Paths
        return "SKIP"
    }
    Test-BgePythonDistinct
    if (-not (Test-Path -LiteralPath $Paths.BgePython -PathType Leaf)) {
        throw "BGE_M3_PYTHON_MISSING: set BGE_M3_PYTHON to a Python executable that serves the optional embedding API."
    }
    if (-not $Paths.BgeScript -or -not (Test-Path -LiteralPath $Paths.BgeScript -PathType Leaf)) {
        throw "BGE_M3_SERVER_MISSING: expected $($Paths.BgeScript). Set BGE_M3_SERVER_SCRIPT."
    }
    Write-RuntimeLog "Starting BGE-M3 with $($Paths.BgePython)" $Paths
    $bgeDir = Split-Path $Paths.BgeScript -Parent
    $started = Start-InsightComponent -Name "bge" -File $Paths.BgePython `
        -ArgumentList @("-m", "uvicorn", "server:app", "--host", "127.0.0.1", "--port", "8011") `
        -WorkDir $bgeDir -Identity "server:app" -Port 8011 -HealthyTest { Test-BgeHealthy }
    if ($started -ne "REUSE") {
        Wait-ComponentReady -Name "bge" -HealthyTest { Test-BgeHealthy -TimeoutSec 60 } -TimeoutSec 360 -IntervalMs 5000
    }
    Write-RuntimeLog "BGE READY" $Paths
    return $started
}

function Start-InsightHub {
    Write-RuntimeLog "=== InsightHub start ===" $Paths
    Write-Host ""
    Write-Host "========== InsightHub START =========="
    Write-Host ""

    if (-not (Test-Path -LiteralPath $Paths.Root -PathType Container)) {
        throw "PROJECT_ROOT_MISSING: $($Paths.Root)"
    }

    Start-Infrastructure
    $infra = Get-InfraStates
    Write-Host ("[{0}/{1}] {2,-20} {3}" -f 1, 7, "Docker Engine", $infra.Engine)
    Write-Host ("[{0}/{1}] {2,-20} {3}" -f 2, 7, "PostgreSQL", $infra.Postgres)
    Write-Host ("[{0}/{1}] {2,-20} {3}" -f 3, 7, "Redis", $infra.Redis)
    Write-RuntimeLog "[1/7] Docker Engine $($infra.Engine)" $Paths
    Write-RuntimeLog "[2/7] PostgreSQL $($infra.Postgres)" $Paths
    Write-RuntimeLog "[3/7] Redis $($infra.Redis)" $Paths
    if ($infra.Engine -ne "READY" -or $infra.Postgres -ne "READY" -or $infra.Redis -ne "READY") {
        throw "INFRA_NOT_READY: Docker=$($infra.Engine) PostgreSQL=$($infra.Postgres) Redis=$($infra.Redis)"
    }

    Start-BgeService | Out-Null
    Write-Host ("[{0}/{1}] {2,-20} {3}" -f 4, 7, "BGE-M3", "READY")
    Write-RuntimeLog "[4/7] BGE-M3 READY" $Paths

    Push-Location $Paths.Backend
    $redis = & $Paths.Python -c "from app.core.config import get_settings; print(get_settings().redis_url)"
    if ($LASTEXITCODE -ne 0 -or -not $redis) {
        Pop-Location
        throw "REDIS_URL_UNAVAILABLE: InsightHub Python could not read settings.redis_url"
    }
    Pop-Location

    $apiStarted = Start-InsightComponent -Name "api" -File $Paths.Python `
        -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8090") `
        -WorkDir $Paths.Backend -Identity "app.main:app" -Port 8090 -HealthyTest { Test-BackendHealthy -Python $Paths.Python }
    if ($apiStarted -ne "REUSE") {
        Wait-ComponentReady -Name "api" -HealthyTest { Test-BackendHealthy -Python $Paths.Python } -TimeoutSec 120
    }
    Write-Host ("[{0}/{1}] {2,-20} {3}" -f 5, 7, "Backend", "READY")
    Write-RuntimeLog "[5/7] Backend READY" $Paths

    $workerStarted = Start-InsightComponent -Name "worker" -File $Paths.Python `
        -ArgumentList @("-m", "rq.cli", "worker", "insighthub", "--url", $redis.Trim(), "--worker-class", "rq.worker.SimpleWorker") `
        -WorkDir $Paths.Backend -Identity "rq.cli" -Port 0 -HealthyTest { Test-WorkerDetected -Python $Paths.Python -Backend $Paths.Backend }
    if ($workerStarted -ne "REUSE") {
        Wait-ComponentReady -Name "worker" -HealthyTest { Test-WorkerDetected -Python $Paths.Python -Backend $Paths.Backend } -TimeoutSec 60
    }
    Write-Host ("[{0}/{1}] {2,-20} {3}" -f 6, 7, "RQ Worker", "READY")
    Write-RuntimeLog "[6/7] RQ Worker READY" $Paths

    $npmPath = Resolve-NpmCommand
    if (-not $npmPath) { throw "NODE_NPM_NOT_FOUND: npm.cmd is required to start the frontend" }
    $frontendStarted = Start-InsightComponent -Name "frontend" -File $npmPath `
        -ArgumentList @("run", "dev", "--", "--host", "127.0.0.1", "--port", "5174", "--strictPort") `
        -WorkDir $Paths.Frontend -Identity "vite" -Port 5174 -HealthyTest { Test-FrontendHealthy }
    if ($frontendStarted -ne "REUSE") {
        Wait-ComponentReady -Name "frontend" -HealthyTest { Test-FrontendHealthy } -TimeoutSec 120
    }
    Write-Host ("[{0}/{1}] {2,-20} {3}" -f 7, 7, "Frontend", "READY")
    Write-RuntimeLog "[7/7] Frontend READY" $Paths

    if (-not (Wait-CoreReady -Paths $Paths -TimeoutSec 30)) {
        throw "CORE_SERVICES_NOT_READY: check logs under logs/runtime and data/run"
    }
    if (-not (Test-BgeHealthy)) {
        throw "BGE_M3_NOT_READY: http://127.0.0.1:8011/health failed. See $(Join-Path $Paths.RunDir 'bge.err.log')"
    }

    $status = Get-RuntimeStatusJson -Python $Paths.Python -Backend $Paths.Backend
    $crawl = "UNKNOWN"
    if ($status.services.crawl4ai) { $crawl = $status.services.crawl4ai.state }
    Write-Host ""
    Write-Host ("Crawl4AI              {0} (Python dependency, not a service)" -f $crawl)
    if ($status.services.crawl4ai -and $status.services.crawl4ai.detail) {
        Write-Host ("                       {0}" -f $status.services.crawl4ai.detail)
    }

    $requiredFailed = $false
    foreach ($item in @(
        @{ Name = "Docker Engine"; State = $infra.Engine },
        @{ Name = "PostgreSQL"; State = $infra.Postgres },
        @{ Name = "Redis"; State = $infra.Redis },
        @{ Name = "BGE-M3"; State = $(if (Test-BgeHealthy) { "READY" } else { "FAILED" }) },
        @{ Name = "Backend"; State = $(if (Test-BackendHealthy -Python $Paths.Python) { "READY" } else { "FAILED" }) },
        @{ Name = "RQ Worker"; State = $(if (Test-WorkerDetected -Python $Paths.Python -Backend $Paths.Backend) { "READY" } else { "FAILED" }) },
        @{ Name = "Frontend"; State = $(if (Test-FrontendHealthy) { "READY" } else { "FAILED" }) }
    )) {
        if ($item.State -ne "READY") { $requiredFailed = $true }
    }
    if ($requiredFailed -or $status.overall -eq "FAILED" -or $status.overall -eq "STARTING") {
        Show-StatusTable $status
        throw "Overall runtime not READY (status=$($status.overall)). Logs: $($Paths.LogDir) and $($Paths.RunDir)"
    }

    Write-Host "======================================"
    Write-Host "Overall: READY"
    Write-Host "Web URL: http://127.0.0.1:5174"
    Write-Host "======================================"
    Show-StatusTable $status

    if (-not $NoBrowser) {
        Start-Process "http://127.0.0.1:5174"
    }
    Write-RuntimeLog "InsightHub start complete (overall=READY)" $Paths
}

function Stop-InsightHub {
    Write-RuntimeLog "=== InsightHub stop ===" $Paths
    Write-Host ""
    Write-Host "========== InsightHub STOP =========="
    Write-Host ""
    $managed = Stop-ManagedServices -Paths $Paths -IncludeBge:$IncludeBgeOnStop
    $compose = @{ postgres = "PRESERVED"; redis = "PRESERVED" }
    if ($StopComposeOnStop) {
        $compose = Stop-ComposeServices -Paths $Paths
    } else {
        Write-RuntimeLog "Compose containers preserved (pass -StopComposeOnStop to stop InsightHub postgres/redis)" $Paths
    }

    $rows = @(
        @{ Name = "Frontend"; State = $managed["frontend"] },
        @{ Name = "RQ Worker"; State = $managed["worker"] },
        @{ Name = "Backend"; State = $managed["api"] },
        @{ Name = "BGE-M3"; State = $(if ($IncludeBgeOnStop) { $managed["bge"] } else { "PRESERVED" }) },
        @{ Name = "PostgreSQL"; State = $compose.postgres },
        @{ Name = "Redis"; State = $compose.redis }
    )
    $index = 1
    foreach ($row in $rows) {
        Write-Host ("[{0}/{1}] {2,-20} {3}" -f $index, 6, $row.Name, $row.State)
        Write-RuntimeLog "[$index/6] $($row.Name) $($row.State)" $Paths
        if ($row.State -eq "FAILED") { $script:LifecycleFailed = $true }
        $index++
    }
    Write-Host ""
    Write-Host "======================================"
    if ($script:LifecycleFailed) {
        Write-Host "Overall: FAILED"
        Write-Host "Logs: $($Paths.LogDir) and $($Paths.RunDir)"
    } else {
        Write-Host "Overall: STOPPED"
    }
    Write-Host "======================================"
}

function Show-Doctor {
    Push-Location $Paths.Backend
    & $Paths.Python -m app.runtime.cli doctor --json
    Pop-Location
}

try {
    switch ($Action) {
        "start" { Start-InsightHub }
        "stop" { Stop-InsightHub }
        "restart" {
            & $PSCommandPath stop -IncludeBgeOnStop -StopComposeOnStop
            if ($LASTEXITCODE -ne 0) { throw "restart stop phase failed with exit $LASTEXITCODE" }
            Start-Sleep -Seconds 2
            if ($NoBrowser) {
                & $PSCommandPath start -NoBrowser
            } else {
                & $PSCommandPath start
            }
            if ($LASTEXITCODE -ne 0) { throw "restart start phase failed with exit $LASTEXITCODE" }
        }
        "status" {
            $status = Get-RuntimeStatusJson -Python $Paths.Python -Backend $Paths.Backend
            Show-StatusTable $status
        }
        "doctor" { Show-Doctor }
    }
} catch {
    Write-Host ""
    Write-Host "InsightHub $Action failed: $($_.Exception.Message)"
    if ($Paths -and $Paths.LogDir) {
        Write-Host "Logs: $($Paths.LogDir)"
        Write-RuntimeLog "$Action FAILED: $($_.Exception.Message)" $Paths
    }
    if ($Paths -and $Paths.RunDir) {
        Write-Host "Process logs: $($Paths.RunDir)"
    }
    exit 1
}

if ($script:LifecycleFailed) { exit 1 }
exit 0
