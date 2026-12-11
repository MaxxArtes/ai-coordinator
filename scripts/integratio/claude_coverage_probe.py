"""Measure how a real Claude Code session uses the Coordinator bridge (gates G11/G12).

Each run creates an isolated project and Coordinator home, opens a bridge
session, configures only project settings (a PreToolUse observer hook) and a
strict MCP config, then runs `claude -p` with a neutral question that does not
name any tool. Coverage is computed from the hook log (every tool call) and
the Core receipts (calls that really went through the ToolBroker).

This calls the local Claude Code CLI with the user's existing login; keep the
model small and the run count low.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parents[2]
HOOK = REPO / "scripts" / "integratio" / "claude_tool_observer.py"
QUESTION = ("In sample.py, what does the function `reconcile_session` return, and which "
            "state does it assign when every planned step completed? Quote the line of its "
            "signature. Be brief.")


def coordinator(home: Path, *args: str) -> dict:
    env = {**os.environ, "PYTHONPATH": str(REPO / "src"), "AI_COORDINATOR_EXPERIMENTAL_BRIDGE": "1"}
    out = subprocess.run([sys.executable, "-m", "ai_coordinator", "--root", str(home), *args],
                         capture_output=True, text=True, env=env, check=True)
    return json.loads(out.stdout)


def run_once(mode: str, model: str, base: Path, index: int) -> dict:
    work = base / f"{mode}-{index}"
    project, home = work / "project", work / "home"
    project.mkdir(parents=True)
    shutil.copyfile(REPO / "src" / "ai_coordinator" / "bridge.py", project / "sample.py")
    task = coordinator(home, "new", "--project", str(project), "--goal", f"coverage {mode}")
    session = coordinator(home, "bridge", "open", "--task", task["id"], "--revision", "1",
                          "--purpose", f"coverage probe {mode}", "--executor-kind", "claude_code",
                          "--max-calls", "40")
    log = work / "hook.jsonl"
    (project / ".claude").mkdir()
    hook_cmd = f'"{sys.executable}" "{HOOK}" --log "{log}" --mode {mode}'
    (project / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"PreToolUse": [
        {"matcher": "*", "hooks": [{"type": "command", "command": hook_cmd, "timeout": 10,
                                     "onFailure": "block"}]}]}}, indent=1), encoding="utf-8")
    mcp = work / "mcp.json"
    mcp.write_text(json.dumps({"mcpServers": {"coord": {
        "type": "stdio", "command": sys.executable, "args": ["-m", "ai_coordinator.mcp_server"],
        "env": {"PYTHONPATH": str(REPO / "src"), "AI_COORDINATOR_EXPERIMENTAL_BRIDGE": "1",
                "AI_COORDINATOR_BRIDGE_SESSION": session["session_id"],
                "AI_COORDINATOR_HOME": str(home)}}}}), encoding="utf-8")
    allowed = ",".join(["Read", "Grep", "Glob", "Bash", "mcp__coord__workspace_read_lines",
                        "mcp__coord__workspace_python_symbols", "mcp__coord__read_batch",
                        "mcp__coord__bridge_status"])
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "AI_COORDINATOR_BRIDGE_SESSION")}
    started = time.monotonic()
    proc = subprocess.run(
        ["claude", "-p", QUESTION, "--model", model, "--output-format", "json", "--strict-mcp-config",
         "--mcp-config", str(mcp), "--setting-sources", "project", "--allowedTools", allowed,
         "--max-turns", "12", "--no-session-persistence"],
        cwd=project, capture_output=True, text=True, encoding="utf-8", env=env, timeout=600,
    )
    elapsed = time.monotonic() - started
    try:
        result = json.loads(proc.stdout)
    except json.JSONDecodeError:
        result = {"parse_error": proc.stdout[-2000:], "stderr": proc.stderr[-2000:]}
    calls = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
    with sqlite3.connect(home / "coordination.sqlite") as db:
        receipts = db.execute(
            "SELECT tool, state FROM bridge_operations WHERE session_id=?", (session["session_id"],)).fetchall()
        audit_pairs = db.execute(
            "SELECT COUNT(DISTINCT correlation_id) FROM tool_broker_audit WHERE decision='completed'").fetchone()[0]
    counts: dict[str, int] = {}
    for call in calls:
        counts[call["category"]] = counts.get(call["category"], 0) + 1
    read_like = counts.get("bridge", 0) + counts.get("native_read", 0) + counts.get("shell", 0)
    usage = result.get("usage", {}) if isinstance(result, dict) else {}
    answer = str(result.get("result", "")) if isinstance(result, dict) else ""
    return {
        "mode": mode, "run": index, "model": model, "exit_code": proc.returncode,
        "elapsed_s": round(elapsed, 2), "num_turns": result.get("num_turns"),
        "cost_usd": result.get("total_cost_usd"),
        "tokens": {k: usage.get(k) for k in ("input_tokens", "output_tokens",
                                               "cache_read_input_tokens", "cache_creation_input_tokens")},
        "tool_calls": [{"tool": c["tool"], "category": c["category"], "decision": c["decision"]} for c in calls],
        "counts": counts,
        "bridge_receipts": [{"tool": t, "state": s} for t, s in receipts],
        "broker_completed_steps": audit_pairs,
        "observed_bridge_share": round(counts.get("bridge", 0) / read_like, 3) if read_like else None,
        "denied_native": sum(1 for c in calls if c["decision"] == "deny"),
        "answer_mentions_signature": "def reconcile_session" in answer,
        "answer_mentions_state": "completed_unacknowledged" in answer,
        "permission_denials": len(result.get("permission_denials") or []) if isinstance(result, dict) else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--modes", nargs="+", default=["cooperative", "mediated"])
    parser.add_argument("--runs", type=int, default=2)
    parser.add_argument("--model", default="haiku")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    base = Path(tempfile.mkdtemp(prefix="coverage-probe-"))
    rows = []
    for index in range(args.runs):
        for mode in args.modes:
            row = run_once(mode, args.model, base, index)
            rows.append(row)
            print(json.dumps({k: row[k] for k in ("mode", "run", "counts", "observed_bridge_share",
                                                   "denied_native", "answer_mentions_signature",
                                                   "answer_mentions_state", "elapsed_s")}), flush=True)
    import importlib.metadata as md
    claude_version = subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.strip()
    payload = {"question": QUESTION, "claude_code": claude_version, "python": sys.version.split()[0],
               "platform": sys.platform, "rows": rows,
               "mcp_sdk": md.version("mcp") if md.packages_distributions().get("mcp") else None}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")
    shutil.rmtree(base, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
