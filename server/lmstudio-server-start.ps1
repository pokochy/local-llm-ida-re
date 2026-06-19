# LM Studio server autostart wrapper  (OpenAI-compatible endpoint, :1234)
#
# Place this script at:  %USERPROFILE%\.local\bin\lmstudio-server-start.ps1
# Then create a shortcut in the Windows Startup folder pointing to:
#   powershell.exe -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File "<path>\lmstudio-server-start.ps1"
#
# Starts the LM Studio backend server headless (the LM Studio GUI is NOT
# required). The model is deliberately NOT preloaded: JIT loading brings it up
# on the first request using the optimized qwen3-8b config, and unloads it on
# TTL to free VRAM.

$lms = Join-Path $env:USERPROFILE ".lmstudio\bin\lms.exe"
if (-not (Test-Path $lms)) { $lms = (Get-Command lms -ErrorAction SilentlyContinue).Source }
if (-not $lms) { Write-Error "lms.exe not found (install LM Studio)"; exit 1 }

& $lms server start
