"""Real Claude Code benchmark for efficiency-002 arms. Measures telemetry from stream-json.

Usage: python3 experiments/bench.py --arms A,B,C,D,E --reps 3 --model haiku --out results/run1
Each run: fresh fixture copy, fresh Coordinator state, isolated CLI config (no user plugins,
strict MCP config, no slash commands, no session persistence).
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REPO = ROOT.parents[1]
sys.path.insert(0, str(HERE))
import fixture  # noqa: E402

PYPATH = f"{REPO / 'src'}:{ROOT / 'prototypes'}"
HOOK = ROOT / "prototypes" / "eff002" / "hook.py"
BASE_PROMPT = "You are working in a read-only investigation. Do not modify files."
COOP = (" A Coordinator MCP server (coord) is available; prefer its tools "
        "(mcp__coord__search, mcp__coord__outline, mcp__coord__read) for reading code.")
ARMS = {
    "A": dict(desc="native", mcp=None, hook=None, tools="Read,Grep,Glob,Bash", extra=""),
    "B": dict(desc="cooperative MCP (deferred) + instructions", mcp="deferred", hook=None,
              tools="Read,Grep,Glob,Bash", extra=COOP),
    "C": dict(desc="hook denies native file tools, MCP deferred", mcp="deferred", hook="deny-native",
              tools="Read,Grep,Glob,Bash", extra=COOP),
    "D": dict(desc="MCP alwaysLoad, native file tools absent", mcp="always", hook=None,
              tools="", extra=COOP),
    "E": dict(desc="native tools, transparent hook mediation via ToolBroker", mcp=None, hook="mediate",
              tools="Read,Grep,Glob,Bash", extra=""),
    "F": dict(desc="hook denies native file tools, MCP alwaysLoad", mcp="always", hook="deny-native",
              tools="Read,Grep,Glob,Bash", extra=COOP),
    # ToolSearch present (default Claude Code tool set behaviour): MCP tools deferred
    "G": dict(desc="cooperative MCP deferred + ToolSearch available", mcp="deferred", hook=None,
              tools="Read,Grep,Glob,Bash,ToolSearch", extra=COOP),
    "H": dict(desc="hook denies native + MCP deferred + ToolSearch (local 'mediated')", mcp="deferred",
              hook="deny-native", tools="Read,Grep,Glob,Bash,ToolSearch", extra=COOP),
    "I": dict(desc="hook denies native + MCP alwaysLoad + ToolSearch", mcp="always", hook="deny-native",
              tools="Read,Grep,Glob,Bash,ToolSearch", extra=COOP),
    "J": dict(desc="native default tools + ToolSearch, no MCP", mcp=None, hook=None,
              tools="Read,Grep,Glob,Bash,ToolSearch", extra=""),
}


def run_arm(arm, model, workdir: Path, max_turns: int, timeout: int):
    spec = ARMS[arm]
    ws = fixture.build(workdir / "ws")
    state = workdir / "state"
    state.mkdir()
    env = dict(os.environ, PYTHONPATH=PYPATH, COORD_CORR_DIR=str(state))
    args = ["claude", "-p", fixture.TASK, "--model", model, "--output-format", "stream-json",
            "--verbose", "--max-turns", str(max_turns), "--no-session-persistence",
            "--strict-mcp-config", "--setting-sources", "local", "--disable-slash-commands",
            "--permission-mode", "dontAsk", "--append-system-prompt", BASE_PROMPT + spec["extra"]]
    allowed = ["Read", "Grep", "Glob", "Bash(grep:*)", "Bash(cat:*)", "Bash(find:*)", "Bash(ls:*)",
               "Bash(head:*)", "Bash(sed:*)", "Bash(wc:*)", "Bash(tail:*)", "Bash(rg:*)",
               "mcp__coord__search", "mcp__coord__outline", "mcp__coord__read", "ToolSearch"]
    args += ["--tools", spec["tools"]] if spec["tools"] else ["--tools", ""]
    args += ["--allowedTools", ",".join(allowed)]
    daemon = None
    if spec["mcp"]:
        srv = {"command": sys.executable, "args": ["-m", "eff002.mcp_srv", "--workspace", str(ws),
               "--state", str(state / "mcp")], "env": {"PYTHONPATH": PYPATH}}
        if spec["mcp"] == "always":
            srv["alwaysLoad"] = True
        cfg = workdir / "mcp.json"
        cfg.write_text(json.dumps({"mcpServers": {"coord": srv}}))
        args += ["--mcp-config", str(cfg)]
    if spec["hook"]:
        env["COORD_HOOK_MODE"] = spec["hook"]
        cmd = f"{sys.executable} {HOOK}"
        hooks = {"PreToolUse": [{"matcher": "Read|Grep|Glob|Bash", "hooks": [{"type": "command", "command": cmd}]}]}
        if spec["hook"] == "mediate":
            sock = Path(tempfile.mkdtemp(prefix="coord")) / "m.sock"
            env["COORD_SOCK"] = str(sock)
            hooks["PostToolUse"] = [{"matcher": "Read|Grep|Glob|Bash", "hooks": [{"type": "command", "command": cmd}]}]
            daemon = subprocess.Popen([sys.executable, "-m", "eff002.daemon", "--workspace", str(ws),
                                       "--state", str(state / "daemon"), "--socket", str(sock)],
                                      env=env, stdout=subprocess.DEVNULL, stderr=open(state / "daemon.err", "w"))
            for _ in range(100):
                if (state / "daemon" / "daemon.ready").exists():
                    break
                time.sleep(0.05)
        args += ["--settings", json.dumps({"hooks": hooks})]
    t0 = time.monotonic()
    proc = subprocess.run(args, cwd=ws, env=env, capture_output=True, text=True, timeout=timeout)
    wall = time.monotonic() - t0
    receipts = None
    if daemon:
        receipts = mediated_receipts(env["COORD_SOCK"], state / "daemon")
        daemon.terminate()
        daemon.wait(5)
    if spec["mcp"]:
        receipts = (receipts or {}) | {"mcp": broker_pairs(state / "mcp")}
    (workdir / "stream.jsonl").write_text(proc.stdout)
    rec = parse(proc.stdout)
    rec.update(arm=arm, desc=spec["desc"], model=model, wall_s=round(wall, 2),
               rc=proc.returncode, stderr_tail=proc.stderr[-400:], receipts=receipts)
    return rec


def broker_pairs(state: Path):
    import sqlite3
    dbs = list(state.rglob("*.db")) + list(state.rglob("*.sqlite*"))
    pairs = {"allowed_completed": 0, "other": 0}
    for db in dbs:
        try:
            con = sqlite3.connect(db)
            rows = con.execute("SELECT correlation_id, decision FROM tool_broker_audit ORDER BY id").fetchall()
        except sqlite3.Error:
            continue
        by = {}
        for c, d in rows:
            by.setdefault(c, []).append(d)
        for seq in by.values():
            pairs["allowed_completed" if seq == ["allowed", "completed"] else "other"] += 1
    return pairs


def mediated_receipts(sock, state: Path):
    ev = [json.loads(l) for l in (state / "eff002-events.jsonl").read_text().splitlines()] \
        if (state / "eff002-events.jsonl").exists() else []
    pre = {e["correlation"] for e in ev if e["name"] == "pre_allow"}
    post = {e["correlation"] for e in ev if e["name"] == "post" and e.get("correlation")}
    return {"pre_allow": len(pre), "pre_deny": sum(e["name"] == "pre_deny" for e in ev),
            "paired": len(pre & post), "pre_without_post": len(pre - post),
            "broker": broker_pairs(state)}


def parse(stdout: str):
    tools, errors, result, init = [], 0, None, None
    for line in stdout.splitlines():
        try:
            m = json.loads(line)
        except json.JSONDecodeError:
            continue
        if m.get("type") == "system" and m.get("subtype") == "init":
            init = {"tools": m.get("tools"), "mcp": m.get("mcp_servers")}
        if m.get("type") == "assistant":
            for b in m["message"].get("content", []):
                if b.get("type") == "tool_use":
                    tools.append(b["name"])
        if m.get("type") == "user":
            c = m.get("message", {}).get("content", [])
            if isinstance(c, list):
                errors += sum(1 for b in c if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("is_error"))
        if m.get("type") == "result":
            result = m
    u = (result or {}).get("usage", {})
    answer, sc = None, {"score": 0.0}
    text = (result or {}).get("result") or ""
    mm = re.search(r"\{.*\}", text, re.S)
    if mm:
        try:
            answer = json.loads(mm.group(0))
            sc = fixture.score(answer)
        except json.JSONDecodeError:
            pass
    inp, cr, cc, out = (u.get("input_tokens", 0), u.get("cache_read_input_tokens", 0),
                        u.get("cache_creation_input_tokens", 0), u.get("output_tokens", 0))
    return {"turns": (result or {}).get("num_turns"), "duration_ms": (result or {}).get("duration_ms"),
            "cost_usd": (result or {}).get("total_cost_usd"), "input": inp, "cache_read": cr,
            "cache_creation": cc, "output": out, "total_tokens": inp + cr + cc + out,
            "uncached_tokens": inp + cc + out, "tool_calls": len(tools),
            "tool_names": tools, "toolsearch_calls": sum(t == "ToolSearch" for t in tools),
            "mcp_calls": sum(t.startswith("mcp__") for t in tools), "tool_errors": errors,
            "denials": len((result or {}).get("permission_denials") or []),
            "init_tool_count": len((init or {}).get("tools") or []),
            "init_tools_mcp": [t for t in (init or {}).get("tools") or [] if t.startswith("mcp__")],
            "score": sc["score"], "answer": answer, "subtype": (result or {}).get("subtype")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arms", default="A,B,C,D,E")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--model", default="haiku")
    ap.add_argument("--max-turns", type=int, default=16)
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    rows = []
    order = [(r, arm) for r in range(a.reps) for arm in a.arms.split(",")]  # interleaved
    for rep, arm in order:
        wd = Path(tempfile.mkdtemp(prefix=f"eff002-{arm}-"))
        try:
            rec = run_arm(arm, a.model, wd, a.max_turns, a.timeout)
        except subprocess.TimeoutExpired:
            rec = {"arm": arm, "error": "timeout"}
        rec["rep"] = rep
        rows.append(rec)
        shutil.copy(wd / "stream.jsonl", a.out / f"stream-{arm}-{rep}.jsonl") if (wd / "stream.jsonl").exists() else None
        print(json.dumps({k: rec.get(k) for k in ("arm", "rep", "score", "turns", "total_tokens",
              "uncached_tokens", "duration_ms", "tool_names", "receipts")}), flush=True)
        with (a.out / "runs.jsonl").open("a") as fh:
            fh.write(json.dumps(rec, default=str) + "\n")


if __name__ == "__main__":
    main()
