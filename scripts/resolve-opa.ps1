# Verify the executable before starting a local protected demo on Windows x64.
$ErrorActionPreference = "Stop"
$Expected = "ceac79fc9f9ee73a27429e8f291f8841d6638768db2e93be2bab277f5fdfaf1c"
$Source = "https://github.com/open-policy-agent/opa/releases/download/v1.23.0/opa_windows_amd64.exe"
$Root = Join-Path $PSScriptRoot "..\.tools"
$Target = Join-Path $Root "opa-1.23.0.exe"
if ($env:MCP_SENTINEL_OPA_EXECUTABLE) {
    $Target = $env:MCP_SENTINEL_OPA_EXECUTABLE
} elseif (-not (Test-Path -LiteralPath $Target -PathType Leaf)) {
    $Installed = Get-Command opa.exe -CommandType Application -ErrorAction SilentlyContinue
    if ($Installed -and (Get-FileHash -LiteralPath $Installed.Source -Algorithm SHA256).Hash -eq $Expected) {
        $Target = $Installed.Source
    } else {
        [System.IO.Directory]::CreateDirectory($Root) | Out-Null
        $TempPath = Join-Path $Root ([guid]::NewGuid().ToString("N") + ".tmp")
        try {
            Write-Host "Downloading OPA 1.23.0 for Windows x64 from the official release..."
            $ProgressPreference = "SilentlyContinue"
            Invoke-WebRequest -Uri $Source -OutFile $TempPath -UseBasicParsing -TimeoutSec 300
            if ((Get-FileHash -LiteralPath $TempPath -Algorithm SHA256).Hash -ne $Expected) {
                throw "OPA download checksum mismatch. No executable was installed."
            }
            [System.IO.File]::Move($TempPath, $Target)
        } finally {
            if (Test-Path -LiteralPath $TempPath) { Remove-Item -LiteralPath $TempPath }
        }
    }
}
if ((Get-FileHash -LiteralPath $Target -Algorithm SHA256).Hash -ne $Expected) {
    throw "Protected mode requires the official Windows x64 OPA 1.23.0 binary. Check the path and checksum."
}
(Resolve-Path -LiteralPath $Target).Path
