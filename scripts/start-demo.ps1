param(
    [int]$Port = 8000,
    [string]$Directory = "",
    [switch]$Resume,
    [switch]$Rebuild
)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$OpaFromEnv = $env:MCP_SENTINEL_OPA_EXECUTABLE
if (-not (Get-Command opa -ErrorAction SilentlyContinue) -and
    (-not $OpaFromEnv -or -not (Test-Path $OpaFromEnv -PathType Leaf))) {
    throw "OPA 1.23.0 must be on PATH or set MCP_SENTINEL_OPA_EXECUTABLE to its executable."
}
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Could not create virtual environment" }
}
$Python = ".venv\Scripts\python.exe"
& $Python -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed" }
if ($Rebuild -or -not (Test-Path "frontend\dist\index.html")) {
    npm --prefix frontend install
    if ($LASTEXITCODE -ne 0) { throw "Frontend dependency installation failed" }
    npm --prefix frontend run build
    if ($LASTEXITCODE -ne 0) { throw "Frontend build failed" }
}
if ($Resume -and -not $Directory) {
    throw "Provide the previously created demo directory using -Directory when resuming."
}
if (-not $Directory) {
    $Directory = "data/demo-" + (Get-Date -Format "yyyyMMdd-HHmmss") + "-" + ([guid]::NewGuid().ToString("N").Substring(0,8))
}
$LaunchArgs = @("-m","app.demo","--directory",$Directory,"--port",$Port)
if ($Resume) { $LaunchArgs += "--resume" }
& $Python @LaunchArgs
