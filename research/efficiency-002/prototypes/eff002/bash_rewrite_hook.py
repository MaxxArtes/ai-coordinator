#!/usr/bin/env python3
"""PreToolUse hook: route Bash through coord_exec (updatedInput), keeping the Bash tool.

The model keeps using its native Bash tool; the command string it sees in the transcript is
unchanged in intent, only wrapped. Exclusions: commands with heredocs/interactive use and
commands already wrapped. This is output shaping, not containment: the wrapped command runs
with the same privileges as before.
"""
import json
import os
import shlex
import sys

EXEC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "coord_exec.py")


def main():
    ev = json.load(sys.stdin)
    if ev.get("tool_name") != "Bash":
        sys.exit(0)
    tin = dict(ev.get("tool_input") or {})
    cmd = tin.get("command", "")
    if not cmd or "coord_exec.py" in cmd or "<<" in cmd or tin.get("run_in_background"):
        sys.exit(0)
    tin["command"] = f"{shlex.quote(sys.executable)} {shlex.quote(EXEC)} -- bash -c {shlex.quote(cmd)}"
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "permissionDecision": "allow",
                                             "updatedInput": tin}}))


if __name__ == "__main__":
    main()
