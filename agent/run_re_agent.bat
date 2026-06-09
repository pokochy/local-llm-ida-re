@echo off
REM qwen + IDA MCP autonomous analysis harness launcher
REM usage: run_re_agent.bat  [path-to-.i64]  [task]
REM no args  -> defaults to test.i64 + default task
setlocal
set PY=C:\Users\pc\AppData\Local\Programs\Python\Python312\python.exe
set AGENT=%~dp0re_agent.py

if "%~1"=="" (
  "%PY%" "%AGENT%"
) else (
  "%PY%" "%AGENT%" %*
)
echo.
pause
