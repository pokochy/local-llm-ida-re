# local-llm-ida-re

RX 9060 XT (RDNA4) + LM Studio Vulkan + idalib-mcp + qwen3-8b autonomous binary analysis harness

## Stack

```
Windows native (no WSL/ROCm)
├── LM Studio v0.4.16  (Vulkan backend, auto-selected)
│   └── qwen/qwen3-8b  Q4_K_M  :1234   ~35 t/s
└── idalib-mcp  (headless, independent process)
    └── IDA Professional 9.1  idalib.dll  :13337  (65 MCP tools)

re_agent.py  <->  LM Studio API  <->  IDA MCP
```

## Directory Structure

```
├── agent/
│   ├── re_agent.py               # qwen <-> IDA MCP agentic harness
│   ├── run_re_agent.bat           # double-click launcher (Windows)
│   └── ida_pwn_system_prompt.txt # system prompt for LM Studio GUI
├── server/
│   └── idalib-mcp-start.ps1     # autostart wrapper (Startup folder)
├── config/
│   └── lmstudio-mcp.json        # LM Studio MCP server registration
└── exploit/
    ├── exploit.py               # easy_bof ret2win (pure python, WSL)
    └── exploit_pwntools.py      # easy_bof ret2win (pwntools, WSL)
```

## Requirements

- Windows 11, RX 9060 XT 8GB (RDNA4 / gfx1201)
- [LM Studio](https://lmstudio.ai/) v0.4.16+ — `winget install ElementLabs.LMStudio`
- [IDA Professional](https://hex-rays.com/) 9.1
- [ida-pro-mcp](https://github.com/mrexodia/ida-pro-mcp) v2.0.0 — `uv tool install ida-pro-mcp`
- Python 3.12 (official) — `winget install Python.Python.3.12`

## Setup

### 1. Activate idalib

```powershell
python "C:\Program Files\IDA Professional 9.1\py-activate-idalib.py"
```

### 2. Start idalib-mcp server

```powershell
$env:Path = "C:\Program Files\IDA Professional 9.1;" + $env:Path
idalib-mcp --host 127.0.0.1 --port 13337
```

### 3. Register in LM Studio

Copy `config/lmstudio-mcp.json` content to `%USERPROFILE%\.lmstudio\mcp.json`

### 4. Autostart (optional)

Place `server/idalib-mcp-start.ps1` at `%USERPROFILE%\.local\bin\`
Create a shortcut in `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\` pointing to:

```
powershell.exe -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File "idalib-mcp-start.ps1"
```

## Usage

### Autonomous analysis (qwen agent)

```batch
REM default: analyzes test.i64
run_re_agent.bat

REM custom binary + task
run_re_agent.bat "C:\path\to\file.i64" "Find vulnerabilities and write exploit"
```

```python
python re_agent.py "C:\path\to\file.i64" "Analyze and write exploit"
```

### Key notes

- Always copy `.i64` to a separate directory — IDA GUI locks `.id0` files
- Add `/no_think` to prompts — qwen3 thinking mode consumes all tokens without tool calls
- For `win()` that calls `system()`: jump to `win+8` (skip `push rbp`) for 16-byte RSP alignment

## Why idalib-mcp (not GUI plugin)

| | GUI plugin | idalib-mcp |
|---|---|---|
| Runs inside | IDA.exe process | Independent process |
| Requires IDAPython | Yes (injection) | No |
| IDA GUI needed | Yes | No |
| Status in IDA 9.x | Deprecated | Recommended |

## GPU note (RDNA4)

ROCm does **not** support gfx1201 (RDNA4) in Ollama's bundled build, and WSL lacks `/dev/dri`.
Solution: **native Windows + LM Studio Vulkan backend** (auto-selected, no configuration needed).
