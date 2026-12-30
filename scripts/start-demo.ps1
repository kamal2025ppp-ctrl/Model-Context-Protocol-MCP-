param(
    [int]$Port = 8000,
    [string]$Directory = "",
    [switch]$Resume,
    [switch]$Rebuild,
    [switch]$Ollama,
    [switch]$Protected,
    [switch]$CheckModel,
    [switch]$Clean
)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
if ($CheckModel -and -not $Ollama) { throw "Use -CheckModel together with -Ollama." }
if ($Protected -and -not $Directory) { $Directory = "data/private-lab" }
$OpaFromEnv = $env:MCP_SENTINEL_OPA_EXECUTABLE
if (-not $Protected -and -not (Get-Command opa -ErrorAction SilentlyContinue) -and
    (-not $OpaFromEnv -or -not (Test-Path $OpaFromEnv -PathType Leaf))) {
    throw "OPA 1.23.0 must be on PATH or set MCP_SENTINEL_OPA_EXECUTABLE to its executable."
}
if ($Resume -and $Clean) { throw 'Clean mode requires a new directory.' }
if ($Resume -and -not $Directory) {
    throw "Provide the previous directory with -Directory when resuming."
}
if ($Directory -and -not $Resume -and (Test-Path -LiteralPath $Directory)) {
    throw "Directory exists. To reopen a previous demo, add -Resume. No files were replaced."
}
if ($Protected) {
    $VerifiedOpa = & (Join-Path $PSScriptRoot "resolve-opa.ps1")
}
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    $DefaultPython = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($DefaultPython -and ((& python.exe -V 2>&1) -match '^Python 3\.12\.')) {
        python.exe -m venv .venv
    } elseif (Get-Command py.exe -ErrorAction SilentlyContinue) {
        py.exe -3.12 -m venv .venv
    } else {
        python -m venv .venv
    }
    if ($LASTEXITCODE -ne 0) { throw "Could not create virtual environment" }
}
$Python = ".venv\Scripts\python.exe"
& $Python -c "import sys; sys.exit(sys.version_info[:2] != (3, 12))"
if ($LASTEXITCODE -ne 0) { throw "Use Python 3.12 for this environment." }
& $Python -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed" }
if ($Rebuild -or -not (Test-Path "frontend\dist\index.html")) {
    Push-Location -LiteralPath (Join-Path $PSScriptRoot "..\frontend")
    try {
        npm.cmd install --no-audit --no-fund
        if ($LASTEXITCODE -ne 0) { throw "Frontend dependency installation failed" }
        npm.cmd run build
        if ($LASTEXITCODE -ne 0) { throw "Frontend build failed" }
    } finally {
        Pop-Location
    }
}
if (-not $Directory) {
    $Directory = "data/demo-" + (Get-Date -Format "yyyyMMdd-HHmmss") + "-" + ([guid]::NewGuid().ToString("N").Substring(0,8))
}
$LaunchArgs = @("-m","app.demo","--directory",$Directory,"--port",$Port)
if ($Resume) { $LaunchArgs += "--resume" }
if ($Protected) { $LaunchArgs += "--protected" }
if ($Clean) { $LaunchArgs += "--clean" }
$PreviousMode = $env:MCP_SENTINEL_OLLAMA
try {
    if ($Protected) { $env:MCP_SENTINEL_OPA_EXECUTABLE = $VerifiedOpa }
    if ($Ollama) {
        $Models = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 8 -MaximumRedirection 0
        if ($Models.models.name -notcontains 'qwen3:4b-instruct') {
            throw "Run ollama pull qwen3:4b-instruct first."
        }
        $env:MCP_SENTINEL_OLLAMA = "1"
        if ($CheckModel) {
            & $Python -m ai_agent.ollama_smoke
            if ($LASTEXITCODE -ne 0) { throw "Local model verification failed. Startup stopped." }
        }
    }
    Write-Host "Demo directory: $Directory"
    & $Python @LaunchArgs
    if ($LASTEXITCODE -ne 0) { throw "Demo stopped with exit code $LASTEXITCODE" }
} finally {
    $env:MCP_SENTINEL_OLLAMA = $PreviousMode
    $env:MCP_SENTINEL_OPA_EXECUTABLE = $OpaFromEnv
}
