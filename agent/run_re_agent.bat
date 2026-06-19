@echo off
REM qwen + IDA MCP autonomous analysis harness launcher
REM   usage: run_re_agent.bat [path-to-.i64] [task]
REM   no args -> uses RE_AGENT_DEFAULT_I64 (see .env.example)
REM Endpoints / model / turn budget come from .env or env vars (see .env.example).
setlocal
set "AGENT=%~dp0re_agent.py"

REM Resolve a Python launcher: prefer the py launcher (version/username agnostic),
REM fall back to python on PATH. Override with RE_AGENT_PY (e.g. a venv python).
if not defined RE_AGENT_PY (
  where py >nul 2>nul && (set "RE_AGENT_PY=py -3.12") || (set "RE_AGENT_PY=python")
)

%RE_AGENT_PY% "%AGENT%" %*
echo.
pause
