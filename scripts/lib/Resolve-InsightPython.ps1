function Resolve-InsightPython {
    param([string]$Root)
    if ($env:INSIGHTHUB_PYTHON) {
        if (-not (Test-Path -LiteralPath $env:INSIGHTHUB_PYTHON -PathType Leaf)) {
            throw "INSIGHTHUB_PYTHON does not point to an executable file"
        }
        return $env:INSIGHTHUB_PYTHON
    }
    $venvPython = Join-Path $Root ".venv\Scripts\python.exe"
    if (Test-Path -LiteralPath $venvPython -PathType Leaf) {
        return $venvPython
    }
    $cmd = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($cmd) {
        return $cmd.Source
    }
    throw "Python was not found. Create .venv or set INSIGHTHUB_PYTHON to a Python 3.11 executable."
}
