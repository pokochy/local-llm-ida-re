#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
re_agent.py  --  qwen(LM Studio) <-> IDA MCP(idalib-mcp) agentic harness

qwen3-8b autonomously calls IDA Pro tools to analyze a binary
and drafts an exploit.

  LM Studio OpenAI API : http://localhost:1234/v1   (model: qwen/qwen3-8b)
  IDA MCP (idalib)     : http://127.0.0.1:13337/mcp

usage:
  python re_agent.py "C:\\Users\\pc\\.lmstudio\\user-files\\test.i64" "analyze and write exploit"
"""
import json, sys, urllib.request, itertools

LLM   = "http://localhost:1234/v1/chat/completions"
MCP   = "http://127.0.0.1:13337/mcp"
MODEL = "qwen/qwen3-8b"

_ids = itertools.count(1)

# ---------- MCP (streamable-http / SSE) ----------
class Mcp:
    def __init__(self):
        self.sid = None
        self._post({"jsonrpc": "2.0", "id": next(_ids), "method": "initialize",
                    "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                               "clientInfo": {"name": "re_agent", "version": "1.0"}}}, want_sid=True)
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def _post(self, body, want_sid=False):
        data = json.dumps(body).encode()
        req = urllib.request.Request(MCP, data=data, method="POST")
        req.add_header("Content-Type", "application/json")
        req.add_header("Accept", "application/json, text/event-stream")
        if self.sid:
            req.add_header("Mcp-Session-Id", self.sid)
        with urllib.request.urlopen(req, timeout=120) as r:
            if want_sid:
                self.sid = r.headers.get("Mcp-Session-Id")
            raw = r.read().decode("utf-8", "replace")
        # SSE? grab the data: line
        if "data:" in raw:
            for line in raw.splitlines():
                if line.startswith("data:"):
                    raw = line[5:].strip()
                    break
        try:
            return json.loads(raw)
        except Exception:
            return {"raw": raw}

    def call(self, name, arguments):
        resp = self._post({"jsonrpc": "2.0", "id": next(_ids), "method": "tools/call",
                           "params": {"name": name, "arguments": arguments}})
        res = resp.get("result", resp)
        if isinstance(res, dict) and res.get("content"):
            return res["content"][0].get("text", "")
        return json.dumps(res)

# ---------- LLM ----------
def chat(messages, tools):
    body = {"model": MODEL, "messages": messages, "tools": tools,
            "tool_choice": "auto", "temperature": 0.15, "max_tokens": 1200}
    req = urllib.request.Request(LLM, data=json.dumps(body).encode(), method="POST")
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read().decode())["choices"][0]["message"]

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

def main():
    i64  = sys.argv[1] if len(sys.argv) > 1 else r"C:\Users\pc\.lmstudio\user-files\test.i64"
    task = sys.argv[2] if len(sys.argv) > 2 else "Analyze the binary and write a working Python exploit."

    mcp = Mcp()
    opened = mcp.call("idb_open", {"input_path": i64})
    sid = None
    try:
        sid = json.loads(opened)["session"]["session_id"]
    except Exception:
        import re
        m = re.search(r'"session_id"\s*:\s*"([0-9a-f]+)"', opened)
        sid = m.group(1) if m else "unknown"
    print(f"[harness] db open, session_id = {sid}\n")

    tools = tool_defs(sid)
    messages = [{"role": "system", "content": SYSTEM.format(sid=sid)},
                {"role": "user", "content": task + " /no_think"}]

    for turn in range(12):
        msg = chat(messages, tools)
        messages.append(msg)
        tcs = msg.get("tool_calls") or []
        if not tcs:
            print("=== qwen FINAL ANSWER ===\n")
            print(msg.get("content", "").strip())
            return
        for tc in tcs:
            fn = tc["function"]["name"]
            try:
                args = json.loads(tc["function"]["arguments"] or "{}")
            except Exception:
                args = {}
            args.setdefault("database", sid)
            print(f"[qwen -> tool] {fn}({json.dumps(args, ensure_ascii=False)})")
            out = mcp.call(fn, args)
            print(f"[tool result] {out[:400]}{'...' if len(out) > 400 else ''}\n")
            messages.append({"role": "tool", "tool_call_id": tc["id"], "content": out})

    print("[harness] reached max turns without a final answer.")

if __name__ == "__main__":
    main()
