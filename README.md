# local-llm-ida-re

![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)
![Python 3.12](https://img.shields.io/badge/Python-3.12-blue.svg)
![Platform: Windows](https://img.shields.io/badge/Platform-Windows%2011-0078D6.svg)
![Model: qwen3-8b](https://img.shields.io/badge/Model-qwen3--8b-success.svg)

A fully local, autonomous binary-analysis harness: an 8B model running on a
consumer AMD GPU drives IDA Pro over MCP to reverse a binary and draft an
exploit — no cloud, no API keys, no CUDA. It targets RDNA4 (RX 9060 XT), where
ROCm is a dead end, by running **LM Studio on the Vulkan backend** and IDA Pro
headless via **idalib-mcp**.

Read this in [한국어 (Korean)](README.ko.md).

> Note: this repo was built around one machine (Windows 11, RX 9060 XT, IDA 9.1).
> All machine-specific values are now configurable via env vars / flags
> (see [Configuration](#configuration)), but treat the defaults as a starting point.

## Stack

```
Windows native  (model stays native; the CLI may run in WSL — see WSL option)
├── LM Studio v0.4.16  (Vulkan backend, auto-selected)
│   └── qwen/qwen3-8b  Q4_K_M  :1234   ~57 t/s  (flash-attn + KV Q8_0, ctx 32768)
└── idalib-mcp  (headless, independent process)
    └── IDA Professional 9.1  idalib.dll  :13337  (~65 MCP tools)

re_agent.py  <->  LM Studio API  <->  IDA MCP
   (or)  qwen-code CLI  <->  LM Studio API  <->  IDA MCP
```

## Directory Structure

```
├── agent/
│   ├── re_agent.py               # qwen <-> IDA MCP agentic harness (configurable)
│   ├── run_re_agent.bat          # double-click launcher (Windows)
│   └── ida_pwn_system_prompt.txt # system prompt for the LM Studio GUI
├── server/
│   ├── idalib-mcp-start.ps1      # IDA MCP (:13337) autostart wrapper
│   └── lmstudio-server-start.ps1 # LM Studio server (:1234) autostart wrapper
├── config/
│   ├── lmstudio-mcp.json         # LM Studio MCP registration (IDA + 3 aux servers)
│   ├── qwen-settings.json        # qwen-code MCP + auth settings (httpUrl form)
│   ├── qwen.env.example          # qwen-code -> LM Studio endpoint env
│   └── qwen3-8b.json             # LM Studio model tuning (flash-attn + KV Q8_0, ctx 32768)
├── exploit/
│   ├── exploit.py                # easy_bof ret2win (pure python, Linux/WSL)
│   └── exploit_pwntools.py       # easy_bof ret2win (pwntools, Linux/WSL)
├── .env.example                  # re_agent.py / server-script configuration
└── LICENSE                       # MIT
```

> Not included: the target binary (`test`) and its `test.i64` database. Supply
> your own (see [Setup, step 5](#5-supply-a-target-binary)).

## Requirements

- Windows 11, RX 9060 XT 8GB (RDNA4 / gfx1201) — or any GPU LM Studio's Vulkan backend supports
- [LM Studio](https://lmstudio.ai/) v0.4.16+ — `winget install ElementLabs.LMStudio`
- [IDA Professional](https://hex-rays.com/) 9.1 (idalib ships with Pro)
- [ida-pro-mcp](https://github.com/mrexodia/ida-pro-mcp) v2.0.0 — `uv tool install ida-pro-mcp`
  - This package provides the **`idalib-mcp`** headless entry point (installed to `%USERPROFILE%\.local\bin\` by `uv tool install`). That is why you install `ida-pro-mcp` but run `idalib-mcp`.
- Python 3.12 (official) — `winget install Python.Python.3.12`
- (optional) [qwen-code](https://github.com/QwenLM/qwen-code) CLI — `npm i -g @qwen-code/qwen-code` (Node 22+)

## Setup

### 1. Activate idalib

```powershell
python "C:\Program Files\IDA Professional 9.1\py-activate-idalib.py"
```

### 2. Start the idalib-mcp server

```powershell
$env:Path = "C:\Program Files\IDA Professional 9.1;" + $env:Path
idalib-mcp --host 127.0.0.1 --port 13337
```

### 3. Start the LM Studio server and load the model config

```powershell
lms server start
```

Apply the tuned model config from `config/qwen3-8b.json` (see
[Performance tuning](#performance-tuning)) so the model loads with flash
attention + Q8_0 KV cache at 32768 context.

### 4. Register the IDA MCP in LM Studio

Copy `config/lmstudio-mcp.json` into `%USERPROFILE%\.lmstudio\mcp.json`
(it also registers three optional [auxiliary MCPs](#auxiliary-mcps); edit the
`filesystem` path or remove them if you do not want them).

### 5. Supply a target binary

The repo ships no binary. To reproduce the bundled example, build/obtain an
`easy_bof` `test` binary and produce its packed database once:

```powershell
# analyze the ELF headless and write test.i64, or just open it once in the IDA GUI
idat64 -B test
```

Point the agent at it with an argument, or set `RE_AGENT_DEFAULT_I64` in `.env`.

### 6. Autostart at logon (optional)

Place `server/idalib-mcp-start.ps1` and `server/lmstudio-server-start.ps1` in
`%USERPROFILE%\.local\bin\`, then add a shortcut for each in
`%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\` pointing to:

```
powershell.exe -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File "<path>\<script>.ps1"
```

This brings up both the IDA MCP (:13337) and the LM Studio server (:1234) at
logon with no GUI. The model is **not** preloaded — JIT loading brings it up on
the first request with the tuned config and unloads it on TTL to free VRAM.

> Security note: the autostart scripts run an executable from a user-writable
> path (`%USERPROFILE%\.local\bin`). Anyone who can write there gets silent
> code execution at every logon. Keep that directory locked down, or move the
> binaries to a non-user-writable location.

## Configuration

`re_agent.py` and the server scripts read everything from flags / env vars /
`.env`, with precedence **flag > env > .env > built-in default**. Copy
`.env.example` to `.env` and edit. Key knobs:

| Variable | Default | Used by |
|---|---|---|
| `RE_AGENT_LLM_URL` | `http://localhost:1234/v1/chat/completions` | re_agent.py |
| `RE_AGENT_MODEL` | `qwen/qwen3-8b` | re_agent.py |
| `RE_AGENT_MCP_URL` | `http://127.0.0.1:13337/mcp` | re_agent.py |
| `RE_AGENT_MAX_TURNS` | `12` | re_agent.py |
| `RE_AGENT_DEFAULT_I64` | (unset) | re_agent.py |
| `IDA_MCP_HOST` / `IDA_MCP_PORT` | `127.0.0.1` / `13337` | idalib-mcp-start.ps1 |
| `IDA_DIR` | auto-detected | idalib-mcp-start.ps1 |
| `RE_AGENT_PY` | `py -3.12` | run_re_agent.bat |

The port `13337` lives in three places (the server, `RE_AGENT_MCP_URL`, and the
MCP JSON) — keep them in sync if you change it.

## Usage

### Autonomous analysis (re_agent.py)

```batch
REM uses RE_AGENT_DEFAULT_I64
run_re_agent.bat

REM custom binary + task
run_re_agent.bat "C:\path\to\file.i64" "Find vulnerabilities and write an exploit"
```

```bash
python agent/re_agent.py "C:\path\to\file.i64" "Analyze and write an exploit" --max-turns 16
```

The harness opens the database itself (`idb_open` -> `session_id`), exposes a
curated 3-tool subset (`list_funcs`, `decompile`, `disasm`) to the model so an
8B is not overwhelmed by the ~65 available tools, loops until the model produces
a final answer, and closes the session (`idb_close`) on every exit path.

### Alternative: qwen-code CLI (full agentic TUI)

[qwen-code](https://github.com/QwenLM/qwen-code) is QwenLM's official agentic
CLI (a gemini-cli fork). Pointed at the LM Studio endpoint it gives a full
Claude-Code-style TUI with built-in read/write/shell tools, driven by the same
local qwen3-8b — a more capable alternative to `re_agent.py`.

```bash
npm i -g @qwen-code/qwen-code        # Node 22+
# config: ~/.qwen/settings.json  (from config/qwen-settings.json)
#         ~/.qwen/.env            (from config/qwen.env.example)
qwen                                  # interactive TUI in any folder
qwen -p "open test.i64 and decompile main"               # non-interactive
qwen --approval-mode yolo -p "analyze test.i64 /no_think" # headless, auto-approve
```

> GOTCHA: qwen-code does **not** read `~/.lmstudio/mcp.json`. The IDA MCP must
> be registered in `~/.qwen/settings.json`, and for streamable-http it uses the
> **`httpUrl`** field (not `url` like LM Studio's config). `config/qwen-settings.json`
> shows the correct shape. Add `/no_think` to curb qwen3's thinking-token blowup.

### Driving the IDA MCP directly (debug / Claude)

The `:13337` streamable-http endpoint is plain JSON-RPC: any client can drive it
with `initialize` -> `notifications/initialized` -> `tools/call`, sending header
`Accept: application/json, text/event-stream` and echoing the `Mcp-Session-Id`
returned by `initialize`. `re_agent.py`'s `Mcp` class is the reference
implementation; Claude (Anthropic) can drive it the same way from PowerShell.

### Key notes

- For a `win()` that calls `system()`: jump to `win+8` (skip `push rbp`) so RSP
  stays 16-byte aligned at glibc's `movaps` — otherwise SIGSEGV.
- Add `/no_think` to prompts — qwen3 thinking mode can consume the whole budget
  without ever calling a tool.

## Performance tuning

qwen3-8b on the 8GB RX 9060 XT is tuned via `config/qwen3-8b.json`. Deploy it to
`~/.lmstudio/.internal/user-concrete-model-default-config/qwen/qwen3-8b.json` —
LM Studio's JIT loader reads that file, so the tuning also applies to the
OpenAI `:1234` endpoint that the agents use.

- **Flash attention ON + KV-cache Q8_0** halves KV memory (0.141 -> 0.075
  MiB/token), letting context go **8192 -> 32768** (the model's native max, 4x)
  while staying fully GPU-offloaded. VRAM ~6.97 / 7.95 GB, warm gen ~**57 t/s**
  (flash/KV add no measurable speed loss vs the untuned ~35 t/s baseline).
- V-cache quantization **requires** flash attention. Valid quant enum:
  `f32 / f16 / q8_0 / q4_0 / q4_1 / iq4_nl / q5_0 / q5_1`.
- Load-time keys (prefix `llm.load.`): `contextLength=32768`,
  `llama.flashAttention=true`, `llama.kCacheQuantizationType` /
  `vCacheQuantizationType = {checked:true, value:"q8_0"}`,
  `llama.acceleration.offloadRatio="max"`, `offloadKVCacheToGpu=true`,
  `llama.cpuThreadPoolSize=6`.
- **Speculative decoding** with a qwen3-0.6b draft was tested and had **no
  effect** (57.6 vs 57.5 t/s): the 8B is already fast and the draft contends for
  the same Vulkan GPU. Negative result — not worth it on this hardware.

## WSL option (qwen-code in Ubuntu, model stays native)

You can run the **CLI** (qwen-code) inside WSL Ubuntu 24.04 while the **model
stays native on Windows** (RDNA4 in WSL is CPU-only ~3 t/s, so the GPU must stay
native). The enabler is **WSL2 mirrored networking**, so WSL `127.0.0.1` mirrors
the Windows loopback and reaches `:1234` / `:13337` with no rebind or firewall change:

```ini
# C:\Users\<you>\.wslconfig
[wsl2]
networkingMode=mirrored
```

```bash
wsl --shutdown                       # from Windows, then reopen WSL
nvm install 22                       # apt node is 18; qwen-code needs >= 22
npm i -g @qwen-code/qwen-code
curl 127.0.0.1:1234/v1/models        # verify the bridge (use 127.0.0.1, not localhost)
```

- Use `127.0.0.1`, **not** `localhost` — mirrored mode has no `::1`.
- NAT mode fails: idalib-mcp (FastMCP) has DNS-rebinding protection, so a
  host-IP connection returns 421/403. Mirrored mode avoids it entirely.

## Auxiliary MCPs

Optional helpers the model can call on demand (registered alongside the IDA MCP
in `config/lmstudio-mcp.json` and `config/qwen-settings.json`):

| Server | Package | Purpose |
|---|---|---|
| sequential-thinking | `@modelcontextprotocol/server-sequential-thinking` | step-by-step reasoning scaffold |
| context7 | `@upstash/context7-mcp` | on-demand, up-to-date library docs |
| filesystem | `@modelcontextprotocol/server-filesystem` | read/search a notes directory |

Registration differs by client: **LM Studio** (`~/.lmstudio/mcp.json`) and
**qwen-code** (`~/.qwen/settings.json`) each keep their own list, and on WSL the
qwen-code list uses `npx -y`. On Windows native, if `npx` wrapping is flaky,
switch a server to `"command": "node"` with the absolute path to its installed
`dist/index.js`.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Connection refused` on :1234 / :13337 | Start LM Studio server (`lms server start`) / idalib-mcp |
| `idb_open` fails / `.id0` Permission denied | IDA GUI has the same `.i64` open and locked its `.id0` — copy the `.i64` elsewhere and open the copy |
| idalib won't open the file | idalib needs a **packed `.i64`**; it cannot open an unpacked `.id0` |
| Model never calls a tool, just "thinks" | Add `/no_think` to the prompt |
| Shell crashes / SIGSEGV on `system()` | Use `win+8` for 16-byte stack alignment |
| qwen-code has no IDA tools | Register the IDA MCP in `~/.qwen/settings.json` with `httpUrl` (not `url`) |

## Why idalib-mcp (not the GUI plugin)

| | GUI plugin | idalib-mcp |
|---|---|---|
| Runs inside | IDA.exe process | Independent process |
| Requires IDAPython | Yes (injection) | No |
| IDA GUI needed | Yes | No |
| Status in IDA 9.x | Deprecated | Recommended |

## GPU note (RDNA4)

ROCm does **not** support gfx1201 (RDNA4) in Ollama's bundled build, and WSL
lacks `/dev/dri`. Solution: **native Windows + LM Studio Vulkan backend**
(auto-selected, no configuration needed). The model always runs native; only the
CLI may run in WSL (see [WSL option](#wsl-option-qwen-code-in-ubuntu-model-stays-native)).

## Responsible use

This repo includes working memory-corruption exploits and a system prompt that
automates exploit development. It is for **authorized** reverse-engineering and
binary exploitation only — your own CTF targets, research labs, or systems you
have explicit permission to test. Keep the MCP servers bound to loopback
(`127.0.0.1`); binding `idalib-mcp` to `0.0.0.0` would expose decompilation and
arbitrary `idb_open` file access on your network.

## License

MIT — see [LICENSE](LICENSE).
