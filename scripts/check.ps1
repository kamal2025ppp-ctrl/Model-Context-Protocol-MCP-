$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$python = Join-Path (Get-Location) ".venv/Scripts/python.exe"
if (-not (Test-Path $python)) { throw "Run scripts/bootstrap.ps1 first" }
& $python -m pip check
if ($LASTEXITCODE -ne 0) { throw "Dependency validation failed" }
& $python -m ruff check app tests
if ($LASTEXITCODE -ne 0) { throw "Lint failed" }
& $python -m ruff format --check app tests
if ($LASTEXITCODE -ne 0) { throw "Format check failed" }
& $python -m compileall -q app tests
if ($LASTEXITCODE -ne 0) { throw "Compilation failed" }
& $python -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Tests failed" }
if (Get-Command opa -ErrorAction SilentlyContinue) {
    opa version
    if ($LASTEXITCODE -ne 0) { throw "OPA version check failed" }
    opa eval --fail --format=raw '1 + 1 == 2'
    if ($LASTEXITCODE -ne 0) { throw "OPA evaluation failed" }
} else { Write-Warning "OPA is not on PATH. Install it before policy development." }
