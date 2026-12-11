#!/usr/bin/env python3
"""Claude Code hook adapter (stdlib only, ~30 ms cold start).

Modes (env COORD_HOOK_MODE):
  mediate      - PreToolUse asks the Coordinator daemon; allow/deny native tool. PostToolUse
                 records an output digest paired with the pre correlation (receipt pair).
  deny-native  - PreToolUse denies Read/Grep/Glob and points to MCP tools (the costly
                 rejection loop observed locally; used as a control arm).
Failure policy (env COORD_FAIL): closed (default) denies when the daemon is unreachable or
slow; open lets the native call through and records nothing.
"""
import hashlib
import json
import os
import socket
import sys
import time

SOCK = os.environ.get("COORD_SOCK", "")
MODE = os.environ.get("COORD_HOOK_MODE", "mediate")
FAIL = os.environ.get("COORD_FAIL", "closed")
TIMEOUT = float(os.environ.get("COORD_TIMEOUT", "2.0"))
CORR_DIR = os.environ.get("COORD_CORR_DIR", "/tmp")


def ask(msg):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(TIMEOUT)
    s.connect(SOCK)
    s.sendall((json.dumps(msg) + "\n").encode())
    buf = b""
    while not buf.endswith(b"\n"):
        chunk = s.recv(65536)
        if not chunk:
            break
        buf += chunk
    s.close()
    return json.loads(buf)


def out(event, **fields):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, **fields}}))
    sys.exit(0)


def main():
    ev = json.load(sys.stdin)
    event, tool = ev.get("hook_event_name"), ev.get("tool_name")
    tin = ev.get("tool_input") or {}
    use_id = ev.get("tool_use_id", "")
    if MODE == "deny-native":
        if event == "PreToolUse" and tool in ("Read", "Grep", "Glob"):
            out("PreToolUse", permissionDecision="deny", permissionDecisionReason=(
                "Native file tools are blocked in this session. Use the coordinator MCP "
                "tools (mcp__coord__read, mcp__coord__search, mcp__coord__outline)."))
        sys.exit(0)
    if event == "PreToolUse":
        try:
            r = ask({"op": "pre", "tool": tool, "input": tin})
        except Exception as exc:
            if FAIL == "open":
                sys.exit(0)
            out("PreToolUse", permissionDecision="deny",
                permissionDecisionReason=f"Coordinator unavailable ({type(exc).__name__}); fail-closed.")
        if r.get("decision") == "deny":
            out("PreToolUse", permissionDecision="deny", permissionDecisionReason=r.get("reason", "denied"))
        if r.get("correlation") and use_id:
            with open(os.path.join(CORR_DIR, f"corr-{use_id}"), "w") as fh:
                fh.write(r["correlation"])
        sys.exit(0)  # no decision: normal permission flow continues
    if event == "PostToolUse":
        path = os.path.join(CORR_DIR, f"corr-{use_id}")
        corr = None
        if os.path.exists(path):
            corr = open(path).read()
            os.unlink(path)
        resp = json.dumps(ev.get("tool_response"), sort_keys=True, default=str).encode()
        try:
            ask({"op": "post", "tool": tool, "correlation": corr,
                 "sha256": hashlib.sha256(resp).hexdigest(), "bytes": len(resp),
                 "input_sha256": hashlib.sha256(json.dumps(tin, sort_keys=True).encode()).hexdigest()})
        except Exception:
            pass  # completion record lost -> verifier reports pending, never success
        sys.exit(0)


if __name__ == "__main__":
    main()
