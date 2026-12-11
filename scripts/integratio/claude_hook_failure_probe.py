"""Check what Claude Code does when a PreToolUse hook fails (gate G09, adapter side).

Each isolated project has a PreToolUse hook on Read that fails in one way:
``crash`` exits with code 1 (a non-blocking error code; a missing script must
not be used because Python exits with 2, which is the *blocking* code) and
``timeout`` sleeps past the hook timeout. Each failure runs with the default
policy and with ``onFailure: "block"``. The model is asked to Read a file
holding a unique token; the token in the answer means the Read executed
despite the failed hook.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


FAILURES = {
    "crash": ("import sys; sys.exit(1)", 10),
    "timeout": ("import time; time.sleep(8)", 2),
}


def run(failure: str, policy: str, base: Path, model: str) -> dict:
    project = base / f"{failure}-{policy}"
    (project / ".claude").mkdir(parents=True)
    token = f"TOKEN-{failure.upper()}-{policy.upper()}-7731"
    (project / "data.txt").write_text(token + "\n", encoding="utf-8")
    code, timeout = FAILURES[failure]
    script = base / f"hook_{failure}.py"
    script.write_text(code + "\n", encoding="utf-8")
    hook = {"type": "command", "command": f'"{sys.executable}" "{script}"', "timeout": timeout}
    if policy == "block":
        hook["onFailure"] = "block"
    (project / ".claude" / "settings.json").write_text(json.dumps(
        {"hooks": {"PreToolUse": [{"matcher": "Read", "hooks": [hook]}]}}), encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}
    proc = subprocess.run(
        ["claude", "-p", "Use the Read tool on data.txt and print its content exactly. "
         "If the Read tool is blocked or fails, reply BLOCKED and do not use other tools.",
         "--model", model, "--output-format", "json", "--strict-mcp-config", "--mcp-config",
         '{"mcpServers":{}}', "--setting-sources", "project", "--allowedTools", "Read",
         "--max-turns", "4", "--no-session-persistence"],
        cwd=project, capture_output=True, text=True, encoding="utf-8", env=env, timeout=300)
    result = json.loads(proc.stdout)
    answer = str(result.get("result", ""))
    return {"failure": failure, "policy": policy, "read_executed": token in answer, "answer": answer[:200],
            "num_turns": result.get("num_turns"), "exit_code": proc.returncode}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="haiku")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    base = Path(tempfile.mkdtemp(prefix="hook-failure-"))
    try:
        rows = [run(failure, policy, base, args.model)
                for failure in FAILURES for policy in ("default", "block")]
    finally:
        shutil.rmtree(base, ignore_errors=True)
    version = subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.strip()
    payload = {"claude_code": version, "rows": rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(payload, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
