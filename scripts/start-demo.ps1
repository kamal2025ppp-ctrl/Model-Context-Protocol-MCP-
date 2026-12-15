param([int]$Port = 8000)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
if (-not (Get-Command opa -ErrorAction SilentlyContinue)) {
    throw "OPA 1.23.0 must be on PATH (or set MCP_SENTINEL_OPA_EXECUTABLE and use the Python launcher)."
}
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Could not create virtual environment" }
}
$Python = ".venv\Scripts\python.exe"
& $Python -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed" }
npm --prefix frontend install
if ($LASTEXITCODE -ne 0) { throw "Frontend dependency installation failed" }
npm --prefix frontend run build
if ($LASTEXITCODE -ne 0) { throw "Frontend build failed" }
$Directory = "data/demo-" + (Get-Date -Format "yyyyMMdd-HHmmss") + "-" + ([guid]::NewGuid().ToString("N").Substring(0,8))
& $Python -m app.demo --directory $Directory --port $Port
