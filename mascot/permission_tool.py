"""The permission prompt tool Claude Code calls before a risky tool runs.

Claude Code starts this script as an MCP server over stdio (see --mcp-config in
runner.py). Each `approve` call is forwarded over a local TCP socket to the
mascot, which asks the person, and the decision is returned to Claude Code.
No Qt here: this process is started by Claude Code, not by the mascot.
"""
from __future__ import annotations

import json
import os
import socket
import sys
import threading

PROTOCOL_FALLBACK = "2024-11-05"
TOOL = {
    "name": "approve",
    "description": "Asks the person at the desktop mascot whether a tool call may run.",
    "inputSchema": {
        "type": "object",
        "properties": {
            "tool_name": {"type": "string"},
            "input": {"type": "object"},
            "tool_use_id": {"type": "string"},
        },
        "required": ["tool_name", "input"],
    },
}


def _ask_mascot(port: int, token: str, args: dict) -> dict:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=10) as s:
            s.settimeout(3600)
            s.sendall((json.dumps({"token": token, **args}) + "\n").encode("utf-8"))
            buf = b""
            while not buf.endswith(b"\n"):
                chunk = s.recv(65536)
                if not chunk:
                    break
                buf += chunk
        reply = json.loads(buf.decode("utf-8")) if buf.strip() else {}
    except (OSError, ValueError) as exc:
        return {"behavior": "deny", "message": f"The mascot could not be asked ({exc})."}
    if reply.get("behavior") == "allow":
        return {"behavior": "allow", "updatedInput": args.get("input", {})}
    return {"behavior": "deny", "message": reply.get("message") or "The person denied this."}


def main(argv: list[str]) -> int:
    port = int(argv[argv.index("--port") + 1])
    token = argv[argv.index("--token") + 1]
    stdin = getattr(sys.stdin, "buffer", None) or os.fdopen(0, "rb")
    stdout = getattr(sys.stdout, "buffer", None) or os.fdopen(1, "wb")
    lock = threading.Lock()

    def send(obj: dict) -> None:
        data = (json.dumps(obj) + "\n").encode("utf-8")
        with lock:
            stdout.write(data)
            stdout.flush()

    def handle(msg: dict) -> None:
        method = msg.get("method")
        mid = msg.get("id")
        if method == "initialize":
            version = (msg.get("params") or {}).get("protocolVersion") or PROTOCOL_FALLBACK
            send({"jsonrpc": "2.0", "id": mid, "result": {
                "protocolVersion": version,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "mascot", "version": "0.1.0"},
            }})
        elif method == "tools/list":
            send({"jsonrpc": "2.0", "id": mid, "result": {"tools": [TOOL]}})
        elif method == "tools/call":
            args = (msg.get("params") or {}).get("arguments") or {}
            decision = _ask_mascot(port, token, args)
            send({"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": json.dumps(decision)}]}})
        elif method == "ping":
            send({"jsonrpc": "2.0", "id": mid, "result": {}})
        elif mid is not None:
            send({"jsonrpc": "2.0", "id": mid,
                  "error": {"code": -32601, "message": f"unknown method {method}"}})

    for raw in stdin:
        raw = raw.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except ValueError:
            continue
        threading.Thread(target=handle, args=(msg,), daemon=True).start()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
