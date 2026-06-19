# local-llm-ida-re (한국어)

![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)
![Python 3.12](https://img.shields.io/badge/Python-3.12-blue.svg)
![Platform: Windows](https://img.shields.io/badge/Platform-Windows%2011-0078D6.svg)
![Model: qwen3-8b](https://img.shields.io/badge/Model-qwen3--8b-success.svg)

완전 로컬에서 동작하는 자율 바이너리 분석 하니스입니다. 소비자용 AMD GPU 위에서
구동되는 8B 모델이 MCP를 통해 IDA Pro를 직접 조종하여 바이너리를 리버싱하고
익스플로잇 초안을 작성합니다. 클라우드도, API 키도, CUDA도 필요하지 않습니다.
ROCm이 막혀 있는 RDNA4(RX 9060 XT)를 대상으로, **LM Studio의 Vulkan 백엔드**와
헤드리스 **idalib-mcp**를 사용합니다.

English version: [README.md](README.md)

> 참고: 이 저장소는 한 대의 장비(Windows 11, RX 9060 XT, IDA 9.1)를 기준으로
> 만들어졌습니다. 장비 종속적인 값은 모두 환경변수/플래그로 설정 가능하도록
> 바꿨지만([설정](#설정) 참고), 기본값은 출발점 정도로 생각하시는 것이 좋습니다.

## 구성 (Stack)

```
Windows 네이티브  (모델은 항상 네이티브, CLI만 WSL 가능 - WSL 옵션 참고)
├── LM Studio v0.4.16  (Vulkan 백엔드, 자동 선택)
│   └── qwen/qwen3-8b  Q4_K_M  :1234   ~57 t/s  (flash-attn + KV Q8_0, ctx 32768)
└── idalib-mcp  (헤드리스, 독립 프로세스)
    └── IDA Professional 9.1  idalib.dll  :13337  (약 65개 MCP 도구)

re_agent.py  <->  LM Studio API  <->  IDA MCP
   (또는)  qwen-code CLI  <->  LM Studio API  <->  IDA MCP
```

## 디렉터리 구조

```
├── agent/
│   ├── re_agent.py               # qwen <-> IDA MCP 에이전트 하니스 (설정 가능)
│   ├── run_re_agent.bat          # 더블클릭 실행 런처 (Windows)
│   └── ida_pwn_system_prompt.txt # LM Studio GUI용 시스템 프롬프트
├── server/
│   ├── idalib-mcp-start.ps1      # IDA MCP (:13337) 자동시작 래퍼
│   └── lmstudio-server-start.ps1 # LM Studio 서버 (:1234) 자동시작 래퍼
├── config/
│   ├── lmstudio-mcp.json         # LM Studio MCP 등록 (IDA + 보조 서버 3종)
│   ├── qwen-settings.json        # qwen-code MCP + 인증 설정 (httpUrl 형식)
│   ├── qwen.env.example          # qwen-code -> LM Studio 엔드포인트 환경변수
│   └── qwen3-8b.json             # LM Studio 모델 튜닝 (flash-attn + KV Q8_0, ctx 32768)
├── exploit/
│   ├── exploit.py                # easy_bof ret2win (순수 파이썬, Linux/WSL)
│   └── exploit_pwntools.py       # easy_bof ret2win (pwntools, Linux/WSL)
├── .env.example                  # re_agent.py / 서버 스크립트 설정
└── LICENSE                       # MIT
```

> 저장소에 포함되지 않은 것: 대상 바이너리(`test`)와 데이터베이스(`test.i64`).
> 직접 준비해야 합니다([셋업 5단계](#5-대상-바이너리-준비) 참고).

## 요구 사항

- Windows 11, RX 9060 XT 8GB (RDNA4 / gfx1201) — 또는 LM Studio Vulkan 백엔드가 지원하는 임의의 GPU
- [LM Studio](https://lmstudio.ai/) v0.4.16+ — `winget install ElementLabs.LMStudio`
- [IDA Professional](https://hex-rays.com/) 9.1 (idalib은 Pro에 포함)
- [ida-pro-mcp](https://github.com/mrexodia/ida-pro-mcp) v2.0.0 — `uv tool install ida-pro-mcp`
  - 이 패키지가 헤드리스 진입점인 **`idalib-mcp`** 를 제공합니다(`uv tool install`이 `%USERPROFILE%\.local\bin\`에 설치). 그래서 설치는 `ida-pro-mcp`로 하고 실행은 `idalib-mcp`로 합니다.
- Python 3.12 (공식 배포판) — `winget install Python.Python.3.12`
- (선택) [qwen-code](https://github.com/QwenLM/qwen-code) CLI — `npm i -g @qwen-code/qwen-code` (Node 22+)

## 셋업

### 1. idalib 활성화

```powershell
python "C:\Program Files\IDA Professional 9.1\py-activate-idalib.py"
```

### 2. idalib-mcp 서버 기동

```powershell
$env:Path = "C:\Program Files\IDA Professional 9.1;" + $env:Path
idalib-mcp --host 127.0.0.1 --port 13337
```

### 3. LM Studio 서버 기동 및 모델 설정 적용

```powershell
lms server start
```

`config/qwen3-8b.json`의 튜닝 설정을 적용해([성능 튜닝](#성능-튜닝) 참고) 모델이
flash attention + Q8_0 KV 캐시 + 컨텍스트 32768로 로드되도록 합니다.

### 4. LM Studio에 IDA MCP 등록

`config/lmstudio-mcp.json`을 `%USERPROFILE%\.lmstudio\mcp.json`으로 복사합니다.
(선택적인 [보조 MCP](#보조-mcp) 3종도 함께 등록됩니다. 원하지 않으면 `filesystem`
경로를 수정하거나 항목을 제거하세요.)

### 5. 대상 바이너리 준비

저장소에는 바이너리가 없습니다. 번들 예제를 재현하려면 `easy_bof`의 `test`
바이너리를 빌드/확보한 뒤 packed 데이터베이스를 한 번 생성합니다.

```powershell
# ELF를 헤드리스로 분석해 test.i64 생성, 또는 IDA GUI에서 한 번 열기만 해도 됩니다
idat64 -B test
```

실행 시 인자로 경로를 넘기거나, `.env`에 `RE_AGENT_DEFAULT_I64`를 설정합니다.

### 6. 로그온 자동시작 (선택)

`server/idalib-mcp-start.ps1`과 `server/lmstudio-server-start.ps1`을
`%USERPROFILE%\.local\bin\`에 두고, 각각의 바로가기를
`%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\`에 만들어 다음을 가리키게 합니다.

```
powershell.exe -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File "<경로>\<스크립트>.ps1"
```

이렇게 하면 로그온 시 IDA MCP(:13337)와 LM Studio 서버(:1234)가 GUI 없이 함께
올라옵니다. 모델은 **미리 로드하지 않습니다.** 첫 요청 시 JIT 로딩이 튜닝된
설정으로 모델을 올리고, TTL이 지나면 언로드하여 VRAM을 확보합니다.

> 보안 참고: 자동시작 스크립트는 사용자 쓰기 가능한 경로
> (`%USERPROFILE%\.local\bin`)의 실행 파일을 구동합니다. 이 경로에 쓰기가
> 가능한 사람은 매 로그온마다 조용히 코드를 실행시킬 수 있습니다. 해당 디렉터리
> 권한을 잠그거나, 실행 파일을 쓰기 불가 위치로 옮기세요.

## 설정

`re_agent.py`와 서버 스크립트는 모든 값을 플래그/환경변수/`.env`에서 읽으며,
우선순위는 **플래그 > 환경변수 > .env > 내장 기본값** 입니다. `.env.example`을
`.env`로 복사해 수정하세요. 주요 항목:

| 변수 | 기본값 | 사용처 |
|---|---|---|
| `RE_AGENT_LLM_URL` | `http://localhost:1234/v1/chat/completions` | re_agent.py |
| `RE_AGENT_MODEL` | `qwen/qwen3-8b` | re_agent.py |
| `RE_AGENT_MCP_URL` | `http://127.0.0.1:13337/mcp` | re_agent.py |
| `RE_AGENT_MAX_TURNS` | `12` | re_agent.py |
| `RE_AGENT_DEFAULT_I64` | (없음) | re_agent.py |
| `IDA_MCP_HOST` / `IDA_MCP_PORT` | `127.0.0.1` / `13337` | idalib-mcp-start.ps1 |
| `IDA_DIR` | 자동 감지 | idalib-mcp-start.ps1 |
| `RE_AGENT_PY` | `py -3.12` | run_re_agent.bat |

포트 `13337`은 세 곳(서버, `RE_AGENT_MCP_URL`, MCP JSON)에 존재합니다. 변경한다면
세 값을 모두 맞추세요.

## 사용법

### 자율 분석 (re_agent.py)

```batch
REM RE_AGENT_DEFAULT_I64 사용
run_re_agent.bat

REM 바이너리 + 작업 직접 지정
run_re_agent.bat "C:\path\to\file.i64" "취약점을 찾아 익스플로잇을 작성하라"
```

```bash
python agent/re_agent.py "C:\path\to\file.i64" "분석 후 익스플로잇 작성" --max-turns 16
```

하니스는 직접 데이터베이스를 열고(`idb_open` -> `session_id`), 8B 모델이 약 65개
도구에 압도되지 않도록 엄선한 3개 도구(`list_funcs`, `decompile`, `disasm`)만
노출하며, 모델이 최종 답을 낼 때까지 반복하고, 어떤 종료 경로에서든
세션을 닫습니다(`idb_close`).

### 대안: qwen-code CLI (완전한 에이전트 TUI)

[qwen-code](https://github.com/QwenLM/qwen-code)는 QwenLM 공식 에이전트 CLI
(gemini-cli 포크)입니다. LM Studio 엔드포인트에 연결하면, 동일한 로컬 qwen3-8b로
구동되는 파일 읽기/쓰기/셸 도구 내장의 Claude Code 스타일 TUI를 제공합니다.
`re_agent.py`보다 더 강력한 대안입니다.

```bash
npm i -g @qwen-code/qwen-code        # Node 22+
# 설정: ~/.qwen/settings.json  (config/qwen-settings.json 기반)
#        ~/.qwen/.env            (config/qwen.env.example 기반)
qwen                                  # 아무 폴더에서나 대화형 TUI
qwen -p "test.i64를 열고 main을 디컴파일하라"               # 비대화형
qwen --approval-mode yolo -p "test.i64 분석 /no_think"      # 헤드리스 자동승인
```

> 함정: qwen-code는 `~/.lmstudio/mcp.json`을 읽지 **않습니다.** IDA MCP는
> `~/.qwen/settings.json`에 등록해야 하며, streamable-http는 LM Studio의 `url`이
> 아니라 **`httpUrl`** 필드를 사용합니다. 올바른 형식은
> `config/qwen-settings.json`에 있습니다. qwen3의 thinking 토큰 폭주를 막으려면
> 프롬프트에 `/no_think`를 추가하세요.

### IDA MCP 직접 구동 (디버깅 / Claude)

`:13337` streamable-http 엔드포인트는 순수 JSON-RPC입니다. 어떤 클라이언트든
`initialize` -> `notifications/initialized` -> `tools/call` 순서로 구동할 수
있으며, 헤더 `Accept: application/json, text/event-stream`을 보내고
`initialize`가 반환한 `Mcp-Session-Id`를 그대로 되돌려주면 됩니다.
`re_agent.py`의 `Mcp` 클래스가 참조 구현이며, Claude(Anthropic)도 PowerShell에서
같은 방식으로 구동할 수 있습니다.

### 핵심 메모

- `system()`을 호출하는 `win()`의 경우: `push rbp`를 건너뛰도록 `win+8`로
  점프해야 glibc의 `movaps`에서 RSP가 16바이트 정렬을 유지합니다. 그렇지 않으면
  SIGSEGV가 발생합니다.
- 프롬프트에 `/no_think`를 넣으세요. qwen3의 thinking 모드는 도구 호출 한 번 없이
  토큰 예산 전부를 소진할 수 있습니다.

## 성능 튜닝

8GB RX 9060 XT에서 qwen3-8b를 `config/qwen3-8b.json`으로 튜닝합니다. 이 파일을
`~/.lmstudio/.internal/user-concrete-model-default-config/qwen/qwen3-8b.json`에
배치하세요. LM Studio의 JIT 로더가 이 파일을 읽기 때문에, 에이전트가 사용하는
OpenAI `:1234` 엔드포인트에도 그대로 적용됩니다.

- **Flash attention ON + KV 캐시 Q8_0** 으로 KV 메모리를 절반으로 줄여(토큰당
  0.141 -> 0.075 MiB), 풀 GPU 오프로드를 유지하면서 컨텍스트를
  **8192 -> 32768**(모델 네이티브 최대치, 4배)로 늘립니다. VRAM 약 6.97 / 7.95 GB,
  워밍 생성속도 약 **57 t/s**(flash/KV 적용으로 인한 속도 손실은 사실상 없음.
  튜닝 전 기준은 약 35 t/s).
- V 캐시 양자화는 flash attention이 **필수**입니다. 유효 양자화 enum:
  `f32 / f16 / q8_0 / q4_0 / q4_1 / iq4_nl / q5_0 / q5_1`.
- 로드 타임 키(prefix `llm.load.`): `contextLength=32768`,
  `llama.flashAttention=true`, `llama.kCacheQuantizationType` /
  `vCacheQuantizationType = {checked:true, value:"q8_0"}`,
  `llama.acceleration.offloadRatio="max"`, `offloadKVCacheToGpu=true`,
  `llama.cpuThreadPoolSize=6`.
- **Speculative decoding**(qwen3-0.6b draft)을 테스트했으나 **효과가
  없었습니다**(57.6 대 57.5 t/s). 8B 자체가 이미 빠르고 draft가 동일한 Vulkan
  GPU를 두고 경합하기 때문입니다. 이 하드웨어에서는 도입하지 않는 것이 맞습니다(음성 결과).

## WSL 옵션 (qwen-code는 Ubuntu에서, 모델은 네이티브 유지)

**CLI**(qwen-code)는 WSL Ubuntu 24.04 안에서 돌리면서 **모델은 Windows
네이티브에 그대로** 둘 수 있습니다(WSL의 RDNA4는 CPU 전용 약 3 t/s라서 GPU는
반드시 네이티브 유지). 핵심은 **WSL2 mirrored 네트워킹**으로, WSL의 `127.0.0.1`이
Windows 루프백을 미러링해 리바인드/방화벽 변경 없이 `:1234` / `:13337`에 도달합니다.

```ini
# C:\Users\<사용자>\.wslconfig
[wsl2]
networkingMode=mirrored
```

```bash
wsl --shutdown                       # Windows에서 실행 후 WSL 재시작
nvm install 22                       # apt의 node는 18, qwen-code는 22+ 필요
npm i -g @qwen-code/qwen-code
curl 127.0.0.1:1234/v1/models        # 브리지 확인 (localhost 말고 127.0.0.1)
```

- `localhost`가 아니라 `127.0.0.1`을 쓰세요. mirrored 모드에는 `::1`이 없습니다.
- NAT 모드는 실패합니다. idalib-mcp(FastMCP)는 DNS 리바인딩 보호가 있어 호스트
  IP로 접속하면 421/403이 납니다. mirrored 모드는 이 문제를 아예 피해 갑니다.

## 보조 MCP

모델이 필요할 때 호출하는 선택적 도우미입니다(IDA MCP와 함께
`config/lmstudio-mcp.json` 및 `config/qwen-settings.json`에 등록).

| 서버 | 패키지 | 용도 |
|---|---|---|
| sequential-thinking | `@modelcontextprotocol/server-sequential-thinking` | 단계적 추론 스캐폴드 |
| context7 | `@upstash/context7-mcp` | 온디맨드 최신 라이브러리 문서 |
| filesystem | `@modelcontextprotocol/server-filesystem` | 노트 디렉터리 읽기/검색 |

등록은 클라이언트별로 다릅니다. **LM Studio**(`~/.lmstudio/mcp.json`)와
**qwen-code**(`~/.qwen/settings.json`)가 각자 목록을 가지며, WSL의 qwen-code
목록은 `npx -y`를 사용합니다. Windows 네이티브에서 `npx` 래핑이 불안정하면 해당
서버를 `"command": "node"` + 설치된 `dist/index.js` 절대경로로 바꾸세요.

## 트러블슈팅

| 증상 | 해결 |
|---|---|
| :1234 / :13337 `Connection refused` | LM Studio 서버(`lms server start`) / idalib-mcp 기동 |
| `idb_open` 실패 / `.id0` Permission denied | IDA GUI가 같은 `.i64`를 열어 `.id0`을 잠금 — `.i64`를 다른 곳으로 복사해 사본을 열기 |
| idalib이 파일을 못 엶 | idalib은 **packed `.i64`** 가 필요. unpacked `.id0`은 못 엽니다 |
| 모델이 도구를 안 부르고 "생각"만 함 | 프롬프트에 `/no_think` 추가 |
| `system()`에서 셸이 죽음 / SIGSEGV | 16바이트 정렬을 위해 `win+8` 사용 |
| qwen-code에 IDA 도구가 없음 | `~/.qwen/settings.json`에 IDA MCP를 `url`이 아닌 `httpUrl`로 등록 |

## 왜 idalib-mcp인가 (GUI 플러그인 대신)

| | GUI 플러그인 | idalib-mcp |
|---|---|---|
| 구동 위치 | IDA.exe 프로세스 내부 | 독립 프로세스 |
| IDAPython 필요 | 예 (인젝션) | 아니오 |
| IDA GUI 필요 | 예 | 아니오 |
| IDA 9.x에서의 상태 | Deprecated | 권장 |

## GPU 메모 (RDNA4)

ROCm은 Ollama 번들 빌드에서 gfx1201(RDNA4)을 **지원하지 않으며**, WSL에는
`/dev/dri`가 없습니다. 해법은 **네이티브 Windows + LM Studio Vulkan 백엔드**
입니다(자동 선택, 별도 설정 불필요). 모델은 항상 네이티브로 구동되며, CLI만 WSL
에서 돌릴 수 있습니다([WSL 옵션](#wsl-옵션-qwen-code는-ubuntu에서-모델은-네이티브-유지) 참고).

## 책임 있는 사용

이 저장소에는 동작하는 메모리 손상 익스플로잇과 익스플로잇 개발을 자동화하는
시스템 프롬프트가 포함되어 있습니다. **허가된** 리버스 엔지니어링 및 바이너리
익스플로잇 용도로만 사용하세요. 본인의 CTF 대상, 연구실, 또는 명시적으로 테스트
허가를 받은 시스템에 한합니다. MCP 서버는 루프백(`127.0.0.1`)에 바인딩된 상태로
유지하세요. `idalib-mcp`를 `0.0.0.0`에 바인딩하면 디컴파일과 임의의 `idb_open`
파일 접근이 네트워크에 노출됩니다.

## 라이선스

MIT — [LICENSE](LICENSE) 참고.
