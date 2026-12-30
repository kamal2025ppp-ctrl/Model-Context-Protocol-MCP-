# Verify the executable before starting a local protected demo on Windows x64.
$ErrorActionPreference = "Stop"
function Get-SentinelOpaDigest([string]$File) {
    $Algorithm = [System.Security.Cryptography.SHA256]::Create()
    try {
        $Stream = [System.IO.File]::OpenRead($File)
        try {
            return [System.BitConverter]::ToString($Algorithm.ComputeHash($Stream)).Replace("-", "")
        } finally {
            $Stream.Dispose()
        }
    } finally {
        $Algorithm.Dispose()
    }
}
$Expected = "ceac79fc9f9ee73a27429e8f291f8841d6638768db2e93be2bab277f5fdfaf1c"
$Source = "https://github.com/open-policy-agent/opa/releases/download/v1.23.0/opa_windows_amd64.exe"
$Root = Join-Path $PSScriptRoot "..\.tools"
$Target = Join-Path $Root "opa-1.23.0.exe"
if ($env:MCP_SENTINEL_OPA_EXECUTABLE) {
    $Target = (Resolve-Path -LiteralPath $env:MCP_SENTINEL_OPA_EXECUTABLE).Path
} elseif (-not (Test-Path -LiteralPath $Target -PathType Leaf)) {
    $Installed = Get-Command opa.exe -CommandType Application -ErrorAction SilentlyContinue
    if ($Installed -and (Get-SentinelOpaDigest $Installed.Source) -eq $Expected) {
        $Target = $Installed.Source
    } else {
        [System.IO.Directory]::CreateDirectory($Root) | Out-Null
        $TempPath = Join-Path $Root ([guid]::NewGuid().ToString("N") + ".tmp")
        try {
            Write-Host "Downloading OPA 1.23.0 for Windows x64 from the official release..."
            $Downloader = [System.Net.WebClient]::new()
            try {
                $Downloader.DownloadFile($Source, $TempPath)
            } finally {
                $Downloader.Dispose()
            }
            if ((Get-SentinelOpaDigest $TempPath) -ne $Expected) {
                throw "OPA download checksum mismatch. No executable was installed."
            }
            [System.IO.File]::Move($TempPath, $Target)
        } finally {
            if (Test-Path -LiteralPath $TempPath) { Remove-Item -LiteralPath $TempPath }
        }
    }
}
if ((Get-SentinelOpaDigest $Target) -ne $Expected) {
    throw "Protected mode requires the official Windows x64 OPA 1.23.0 binary. Check the path and checksum."
}
(Resolve-Path -LiteralPath $Target).Path
