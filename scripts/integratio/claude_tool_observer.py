"""Experimental Claude Code PreToolUse hook: observe every tool call, optionally route reads.

Usage in .claude/settings.json (see docs/core-evolution-001/CLAUDE_CODE_ADAPTER.md):

    {"hooks": {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command",
        "command": "python <path>/claude_tool_observer.py --log <file> --mode cooperative",
        "timeout": 10, "onFailure": "block"}]}]}}

Modes:
  cooperative  log only; the agent may use native tools.
  mediated     deny native Read/Grep/Glob and point the agent to the Coordinator
               bridge tools. Bash/PowerShell remain an uncovered bypass and are
               only logged.
  mediated_search
               deny only Grep/Glob (navigation), observe Read. For editing tasks:
               Claude Code reaches for Read before Edit, so denying Read costs a
               turn; Read stays observed and uncovered.

Any internal error exits with code 2 so a mandatory policy fails closed.
"""
from __future__ import annotations

import argparse
import json
import sys
import time

NATIVE_READS = {"Read", "Grep", "Glob"}
NAVIGATION = {"Grep", "Glob"}
SHELLS = {"Bash", "PowerShell"}
BRIDGE_PREFIX = "mcp__"
BRIDGE_TOOLS = {"workspace_read_lines", "workspace_python_symbols", "workspace_search", "read_batch",
                "bridge_status"}


def classify(tool_name: str) -> str:
    if tool_name.startswith(BRIDGE_PREFIX) and tool_name.rsplit("__", 1)[-1] in BRIDGE_TOOLS:
        return "bridge"
    if tool_name in NATIVE_READS:
        return "native_read"
    if tool_name in SHELLS:
        return "shell"
    return "other"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--log", required=True)
    parser.add_argument("--mode", choices=["cooperative", "mediated", "mediated_search"], default="cooperative")
    args = parser.parse_args()
    payload = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    tool = str(payload.get("tool_name", ""))
    category = classify(tool)
    denied = {"mediated": NATIVE_READS, "mediated_search": NAVIGATION}.get(args.mode, set())
    decision = "deny" if tool in denied else "observe"
    record = {
        "ts": time.time(), "mode": args.mode, "session_id": payload.get("session_id"),
        "tool_use_id": payload.get("tool_use_id"), "tool": tool, "category": category,
        "decision": decision, "agent_id": payload.get("agent_id"),
        "input_keys": sorted((payload.get("tool_input") or {}).keys()),
    }
    with open(args.log, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    if decision == "deny":
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": (
                "Leituras deste projeto passam pelo AI Coordinator. Use as ferramentas MCP "
                "workspace_search, workspace_read_lines, workspace_python_symbols ou read_batch."),
        }}))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:  # fail closed: exit 2 blocks the tool call
        print(f"claude_tool_observer: {type(error).__name__}", file=sys.stderr)
        sys.exit(2)
