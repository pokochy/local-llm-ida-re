#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
re_agent.py  --  qwen(LM Studio) <-> IDA MCP(idalib-mcp) agentic harness

qwen3-8b autonomously calls IDA Pro tools to analyze a binary and drafts an
exploit. Talks to two local HTTP services:

  LM Studio OpenAI API : http://localhost:1234/v1/chat/completions  (qwen/qwen3-8b)
  IDA MCP (idalib)     : http://127.0.0.1:13337/mcp

Every endpoint / model / turn-budget is configurable via a flag or env var,
with precedence  flag > real env > .env file > built-in default.  See
`.env.example` at the repo root.

usage:
  python re_agent.py [I64_PATH] [TASK] [--llm-url URL] [--mcp-url URL] \
                     [--model NAME] [--max-turns N]

example:
  python re_agent.py "%USERPROFILE%\\samples\\test.i64" "analyze and write an exploit"

RESPONSIBLE USE: this drafts working memory-corruption exploits. Run it only
against binaries you are authorized to analyze (your own CTF targets, a
research lab, etc.).
"""
import argparse
import itertools
import json
import os
import re
import socket
import sys
import urllib.error
import urllib.request

_ids = itertools.count(1)

# in-context cap for a single tool result fed back to the model (chars).
# the console always prints a short preview regardless of this value.
MAX_TOOL_RESULT = 6000


# ---------- minimal .env loader (stdlib only, no dependency) ----------
def load_dotenv():
    """Populate os.environ from the first `.env` found (cwd, then the repo
    root) without overriding values already present in the real environment."""
    here = os.path.dirname(os.path.abspath(__file__))
    for path in (os.path.join(os.getcwd(), ".env"),
                 os.path.join(here, "..", ".env"),
                 os.path.join(here, ".env")):
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())
        return


# ---------- HTTP helper ----------
def _http_post(url, body, headers, timeout):
    data = json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method="POST")
    for k, v in headers.items():
        req.add_header(k, v)
    return urllib.request.urlopen(req, timeout=timeout)


def _sse_last_data(raw):
    """Concatenate the `data:` lines of the LAST SSE event and return them.
    SSE allows an event's data to span several consecutive `data:` lines and
    a stream to carry several events; we want the final complete one."""
    events, cur = [], []
    for line in raw.splitlines():
        if line.startswith("data:"):
            cur.append(line[5:].lstrip())
        elif line == "" and cur:
            events.append("\n".join(cur))
            cur = []
    if cur:
        events.append("\n".join(cur))
    return events[-1] if events else raw


# ---------- MCP (streamable-http / SSE) ----------
class Mcp:
    def __init__(self, url):
        self.url = url
        self.sid = None
        self._post({"jsonrpc": "2.0", "id": next(_ids), "method": "initialize",
                    "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                               "clientInfo": {"name": "re_agent", "version": "1.1"}}},
                   want_sid=True)
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def _post(self, body, want_sid=False):
        headers = {"Content-Type": "application/json",
                   "Accept": "application/json, text/event-stream"}
        if self.sid:
            headers["Mcp-Session-Id"] = self.sid
        try:
            r = _http_post(self.url, body, headers, timeout=120)
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:500]
            raise RuntimeError(f"MCP HTTP {e.code} from {self.url}: {detail}") from None
        except (urllib.error.URLError, socket.timeout, OSError) as e:
            raise RuntimeError(f"MCP unreachable at {self.url}: {e}") from None
        with r:
            if want_sid:
                self.sid = r.headers.get("Mcp-Session-Id")
            ctype = (r.headers.get("Content-Type") or "").lower()
            raw = r.read().decode("utf-8", "replace")
        # decide SSE vs JSON by Content-Type, never by a substring of the body
        if "text/event-stream" in ctype:
            raw = _sse_last_data(raw)
        try:
            return json.loads(raw)
        except Exception:
            return {"raw": raw}

    def call(self, name, arguments):
        resp = self._post({"jsonrpc": "2.0", "id": next(_ids), "method": "tools/call",
                           "params": {"name": name, "arguments": arguments}})
        if isinstance(resp, dict) and resp.get("error"):
            return f"ERROR: MCP tool '{name}' failed: {json.dumps(resp['error'])}"
        res = resp.get("result", resp) if isinstance(resp, dict) else resp
        if isinstance(res, dict):
            content = res.get("content")
            if isinstance(content, list) and content:
                first = content[0]
                if isinstance(first, dict) and "text" in first:
                    return first["text"]
            if "raw" in res:
                return res["raw"]
        return json.dumps(res)


# ---------- LLM ----------
def chat(url, model, messages, tools):
    """Return the first choice dict (so the caller can read finish_reason)."""
    body = {"model": model, "messages": messages, "tools": tools,
            "tool_choice": "auto", "temperature": 0.15, "max_tokens": 2048}
    headers = {"Content-Type": "application/json"}
    try:
        r = _http_post(url, body, headers, timeout=300)
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"LLM HTTP {e.code} from {url}: {detail}") from None
    except (urllib.error.URLError, socket.timeout, OSError) as e:
        raise RuntimeError(f"LLM unreachable at {url}: {e}") from None
    with r:
        data = json.loads(r.read().decode("utf-8", "replace"))
    if data.get("error"):
        raise RuntimeError(f"LLM error: {json.dumps(data['error'])}")
    choices = data.get("choices")
    if not choices:
        raise RuntimeError(f"LLM returned no choices: {json.dumps(data)[:300]}")
    return choices[0]


# ---------- tool schemas exposed to qwen (curated subset) ----------
def tool_defs(sid):
    db = {"type": "string", "description": f"session id (use '{sid}')"}
    return [
        {"type": "function", "function": {"name": "list_funcs",
            "description": "List functions in the database",
            "parameters": {"type": "object", "properties": {
                "database": db, "queries": {"type": "object", "description": "e.g. {\"count\":0}"}},
                "required": ["database", "queries"]}}},
        {"type": "function", "function": {"name": "decompile",
            "description": "Decompile a function to C (Hex-Rays)",
            "parameters": {"type": "object", "properties": {
                "database": db, "addr": {"type": "string", "description": "function name or address"}},
                "required": ["database", "addr"]}}},
        {"type": "function", "function": {"name": "disasm",
            "description": "Disassemble a function (asm + stack frame layout)",
            "parameters": {"type": "object", "properties": {
                "database": db, "addr": {"type": "string"}},
                "required": ["database", "addr"]}}},
    ]


SYSTEM = """You are an expert reverse-engineering and binary-exploitation (pwn) assistant.
You control IDA Pro via tools. The database is ALREADY OPEN, session id = {sid}.
Pass database="{sid}" on EVERY tool call.

Methodology for a CTF stack-overflow:
1) list_funcs -> look for win/backdoor/flag/system.
2) decompile main and suspicious functions. Find where a fixed-size buffer is
   overflowed (e.g. read(0, buf, N) with N > sizeof(buf)).
3) Use disasm to read the stack frame: offset to return address = buffer offset
   + 8 (saved rbp) on x86-64.
4) ret2win payload (x86-64): b"A"*offset + p64(target).
   If target calls system(), jump PAST its `push rbp` (target+8) so RSP stays
   16-byte aligned (otherwise glibc system() crashes at movaps).
5) Produce a COMPLETE Python exploit (struct/pwntools) as the final answer.

Rules: call ONE tool at a time, then wait for the result. Be concise. /no_think"""


def _extract_sid(opened):
    """Pull session_id out of the idb_open response; return None on failure."""
    try:
        return json.loads(opened)["session"]["session_id"]
    except Exception:
        m = re.search(r'"session_id"\s*:\s*"([0-9a-fA-F-]+)"', opened)
        return m.group(1) if m else None


def main():
    load_dotenv()
    p = argparse.ArgumentParser(description="qwen <-> IDA MCP agentic RE harness")
    p.add_argument("i64", nargs="?", default=os.environ.get("RE_AGENT_DEFAULT_I64"),
                   help="path to the packed .i64 (or set RE_AGENT_DEFAULT_I64)")
    p.add_argument("task", nargs="?",
                   default="Analyze the binary and write a working Python exploit.")
    p.add_argument("--llm-url", default=os.environ.get(
        "RE_AGENT_LLM_URL", "http://localhost:1234/v1/chat/completions"))
    p.add_argument("--mcp-url", default=os.environ.get(
        "RE_AGENT_MCP_URL", "http://127.0.0.1:13337/mcp"))
    p.add_argument("--model", default=os.environ.get("RE_AGENT_MODEL", "qwen/qwen3-8b"))
    p.add_argument("--max-turns", type=int,
                   default=int(os.environ.get("RE_AGENT_MAX_TURNS", "12")))
    args = p.parse_args()

    if not args.i64:
        p.error("provide an .i64 path as the first argument or set RE_AGENT_DEFAULT_I64")

    mcp = Mcp(args.mcp_url)
    opened = mcp.call("idb_open", {"input_path": args.i64})
    sid = _extract_sid(opened)
    if not sid:
        print(f"[harness] FATAL: idb_open returned no session_id:\n{opened[:400]}",
              file=sys.stderr)
        sys.exit(1)
    print(f"[harness] db open, session_id = {sid}\n")

    tools = tool_defs(sid)
    messages = [{"role": "system", "content": SYSTEM.format(sid=sid)},
                {"role": "user", "content": args.task}]
    try:
        for _turn in range(args.max_turns):
            choice = chat(args.llm_url, args.model, messages, tools)
            msg = choice.get("message", {}) or {}
            tcs = msg.get("tool_calls") or []
            # append a normalized assistant message (avoid replaying server-only fields)
            asst = {"role": "assistant", "content": msg.get("content") or ""}
            if tcs:
                asst["tool_calls"] = tcs
            messages.append(asst)

            if not tcs:
                print("=== qwen FINAL ANSWER ===\n")
                print((msg.get("content") or "").strip())
                return
            if choice.get("finish_reason") == "length":
                print("[harness] warning: response truncated by max_tokens", file=sys.stderr)

            for tc in tcs:
                fn = tc["function"]["name"]
                raw_args = tc["function"].get("arguments") or "{}"
                try:
                    cargs = json.loads(raw_args)
                except Exception:
                    out = ("ERROR: your tool-call arguments were not valid JSON "
                           "(likely truncated). Re-issue the call with shorter arguments.")
                    print(f"[qwen -> tool] {fn} (bad/truncated args)\n[tool result] {out}\n")
                    messages.append({"role": "tool", "tool_call_id": tc["id"], "content": out})
                    continue
                cargs.setdefault("database", sid)
                print(f"[qwen -> tool] {fn}({json.dumps(cargs, ensure_ascii=False)})")
                try:
                    out = mcp.call(fn, cargs)
                except Exception as e:
                    out = f"ERROR: {e}"
                preview = out[:400] + ("..." if len(out) > 400 else "")
                print(f"[tool result] {preview}\n")
                if len(out) > MAX_TOOL_RESULT:
                    out = out[:MAX_TOOL_RESULT] + f"\n...[truncated {len(out) - MAX_TOOL_RESULT} chars]"
                messages.append({"role": "tool", "tool_call_id": tc["id"], "content": out})

        print("[harness] reached max turns without a final answer.")
    finally:
        # release the IDA database session on every exit path (clean / max-turns /
        # crash). Best-effort: never let cleanup mask the original error.
        try:
            closed = mcp.call("idb_close", {"database": sid})
            print(f"[harness] idb_close: {closed[:120]}")
        except Exception as e:
            print(f"[harness] idb_close failed: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
