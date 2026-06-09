# idalib-mcp autostart wrapper
# Place this script at: %USERPROFILE%\.local\bin\idalib-mcp-start.ps1
# Create a shortcut in the Windows Startup folder pointing to:
#   powershell.exe -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File "<path>\idalib-mcp-start.ps1"

$env:Path = "C:\Program Files\IDA Professional 9.1;" + $env:Path
$log = "C:\Users\pc\.lmstudio\server-logs\idalib-mcp-$(Get-Date -Format 'yyyy-MM-dd').log"

# Ensure log directory exists
$logDir = Split-Path $log
if (-not (Test-Path $logDir)) { New-Item -ItemType Directory -Force $logDir | Out-Null }

& "C:\Users\pc\.local\bin\idalib-mcp.exe" `
    --host 127.0.0.1 --port 13337 `
    2>&1 | Tee-Object -FilePath $log
