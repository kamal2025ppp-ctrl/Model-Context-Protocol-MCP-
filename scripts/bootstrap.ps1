$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
py -3.12 -m venv .venv
if ($LASTEXITCODE -ne 0) { throw "Python 3.12 virtual environment creation failed" }
$python = Join-Path (Get-Location) ".venv/Scripts/python.exe"
& $python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed" }
& $python -m pip install -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed" }
& $python -m pip check
if ($LASTEXITCODE -ne 0) { throw "Dependency validation failed" }
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
& $python -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Smoke tests failed" }
Write-Host "Python infrastructure ready. OPA is checked separately."
