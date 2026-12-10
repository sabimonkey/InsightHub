function Get-PostgresDatabaseName {
    param([string]$Url)
    if (-not $Url) { return "" }
    $withoutQuery = $Url.Split("?")[0]
    $slash = $withoutQuery.LastIndexOf("/")
    if ($slash -lt 0) { return "" }
    return $withoutQuery.Substring($slash + 1)
}

function Assert-IsolatedTestDatabaseUrl {
    param([string]$Url)
    if (-not $Url) {
        throw "TEST_DATABASE_URL is required. Refusing DATABASE_URL from .env and the operator database."
    }
    $name = Get-PostgresDatabaseName -Url $Url
    if (-not $name.ToLowerInvariant().EndsWith("_test")) {
        throw "Refusing database name '$name'. Tests only use a database whose name ends with _test."
    }
    if ($Url -match ':5434(/|\?|$)') {
        throw "Refusing PostgreSQL port 5434. Tests must not use the operator database."
    }
    if ($Url -match ':15434(/|\?|$)') {
        throw "Refusing PostgreSQL port 15434. Tests must not use the local-install operator database."
    }
}

function Assert-IsolatedTestRedisUrl {
    param([string]$Url)
    if (-not $Url) {
        throw "TEST_REDIS_URL is required. Refusing REDIS_URL from .env and the operator Redis."
    }
    if ($Url -match ':6380(/|\?|$)') {
        throw "Refusing Redis port 6380. Tests must use the isolated compose.test.yaml Redis."
    }
}

function Ensure-InsightTestCompose {
    param([string]$Root)
    $composeFile = Join-Path $Root "compose.test.yaml"
    if (-not (Test-Path -LiteralPath $composeFile)) {
        throw "Missing compose.test.yaml. Isolated test PostgreSQL/Redis is required."
    }
    Write-Host "Starting isolated test Compose project insighthub_pytest"
    docker compose -p insighthub_pytest -f $composeFile up -d --wait
    if ($LASTEXITCODE -ne 0) {
        throw "Isolated test Compose failed to start. verify.ps1 will not fall back to the operator database or Redis."
    }
}
