# idalib-mcp autostart wrapper  (IDA MCP headless server, :13337)
#
# Place this script at:  %USERPROFILE%\.local\bin\idalib-mcp-start.ps1
# Then create a shortcut in the Windows Startup folder pointing to:
#   powershell.exe -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File "<path>\idalib-mcp-start.ps1"
#
# All machine-specific values are parameterized (flag > env > auto-detect),
# so no path is hardcoded to one username or IDA version.

param(
    # IDA install dir; auto-detected from "C:\Program Files\IDA*" (newest) if unset
    [string]$IdaDir   = $env:IDA_DIR,
    [string]$BindHost = $(if ($env:IDA_MCP_HOST) { $env:IDA_MCP_HOST } else { '127.0.0.1' }),
    [int]   $Port     = $(if ($env:IDA_MCP_PORT) { [int]$env:IDA_MCP_PORT } else { 13337 })
)

if (-not $IdaDir) {
    $IdaDir = (Get-ChildItem 'C:\Program Files\IDA*' -Directory -ErrorAction SilentlyContinue |
               Sort-Object Name -Descending | Select-Object -First 1).FullName
}
if ($IdaDir) { $env:Path = "$IdaDir;" + $env:Path }

# Resolve idalib-mcp from PATH (where "uv tool install ida-pro-mcp" puts it),
# falling back to the per-user uv bin dir.
$exe = (Get-Command idalib-mcp -ErrorAction SilentlyContinue).Source
if (-not $exe) { $exe = Join-Path $env:USERPROFILE '.local\bin\idalib-mcp.exe' }
if (-not (Test-Path $exe)) { Write-Error "idalib-mcp not found (install: uv tool install ida-pro-mcp)"; exit 1 }

$log = Join-Path $env:USERPROFILE ".lmstudio\server-logs\idalib-mcp-$(Get-Date -Format 'yyyy-MM-dd').log"
$logDir = Split-Path $log
if (-not (Test-Path $logDir)) { New-Item -ItemType Directory -Force $logDir | Out-Null }

& $exe --host $BindHost --port $Port 2>&1 | Tee-Object -FilePath $log
