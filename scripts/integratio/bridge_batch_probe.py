"""Reproduce CP-002 on the product bridge and extend it to batches of 2..8 steps.

For each batch size N, twelve paired rounds run in one MCP stdio session with
alternating order: N individual `workspace_read_lines` calls versus one
`read_batch` with the same N ranges. Every step must return the expected lines
and a verified receipt, and every correlation ID must have exactly the
allowed/completed audit pair in the Core SQLite store.

The MCP client is this script, so the bridge observes a non-agent executor;
the session is opened with ``--executor-kind any``.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
import platform
import sqlite3
from statistics import median
import subprocess
import sys
import tempfile
from time import perf_counter_ns

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

REPO = Path(__file__).resolve().parents[2]
ROUNDS = 12
LINES = 1000


def fixture() -> str:
    return "\n".join(f"line {number:04d} " + "abcdefghij" * 3 for number in range(1, LINES + 1)) + "\n"


def ranges(count: int) -> list[tuple[int, int]]:
    step = LINES // count
    return [(1 + index * step + 2, 1 + index * step + 7) for index in range(count)]


def payload(result) -> dict:
    structured = getattr(result, "structured_content", None) or getattr(result, "structuredContent", None)
    if isinstance(structured, dict):
        return structured.get("result", structured) if set(structured) == {"result"} else structured
    if getattr(result, "is_error", False) or getattr(result, "isError", False):
        raise RuntimeError(result.content[0].text)
    return json.loads(result.content[0].text)


def coordinator(home: Path, *args: str) -> dict:
    env = {**os.environ, "PYTHONPATH": str(REPO / "src"), "AI_COORDINATOR_EXPERIMENTAL_BRIDGE": "1"}
    out = subprocess.run([sys.executable, "-m", "ai_coordinator", "--root", str(home), *args],
                         capture_output=True, text=True, env=env, check=True)
    return json.loads(out.stdout)


async def measure(sizes: list[int]) -> dict:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        project, home = Path(tmp) / "project", Path(tmp) / "home"
        project.mkdir()
        source = fixture()
        (project / "fixture.txt").write_text(source, encoding="utf-8")
        lines = source.splitlines()
        task = coordinator(home, "new", "--project", str(project), "--goal", "batch probe")
        budget = sum(2 * ROUNDS * size for size in sizes) + 10
        session = coordinator(home, "bridge", "open", "--task", task["id"], "--revision", "1",
                              "--purpose", "CP-002 local reproduction", "--executor-kind", "any",
                              "--max-calls", str(budget), "--ttl", "3600")
        params = StdioServerParameters(
            command=sys.executable, args=["-m", "ai_coordinator.mcp_server"],
            env={**os.environ, "PYTHONPATH": str(REPO / "src"), "AI_COORDINATOR_EXPERIMENTAL_BRIDGE": "1",
                 "AI_COORDINATOR_BRIDGE_SESSION": session["session_id"], "AI_COORDINATOR_HOME": str(home)})
        rows, seen = [], set()
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as client:
                await client.initialize()
                await client.list_tools()
                await client.call_tool("bridge_status", {})
                for size in sizes:
                    plan = [{"path": "fixture.txt", "start_line": lo, "end_line": hi} for lo, hi in ranges(size)]
                    expected = [lines[lo - 1:hi] for lo, hi in ranges(size)]
                    for number in range(ROUNDS):
                        arms = ["individual", "batch"] if number % 2 == 0 else ["batch", "individual"]
                        for arm in arms:
                            start = perf_counter_ns()
                            if arm == "batch":
                                body = payload(await client.call_tool("read_batch", {"steps": [
                                    {"tool": "workspace_read_lines", "parameters": item} for item in plan]}))
                                got = [step["result"]["lines"] for step in body["steps"]]
                                receipts = body["receipt"]["completion"]["steps"]
                                verified = body["receipt"]["completion"]["verified"]
                                envelopes = [body]
                            else:
                                envelopes = [payload(await client.call_tool("workspace_read_lines", item))
                                             for item in plan]
                                got = [env["result"]["lines"] for env in envelopes]
                                receipts = [s for env in envelopes for s in env["receipt"]["completion"]["steps"]]
                                verified = all(env["receipt"]["completion"]["verified"] for env in envelopes)
                            elapsed = perf_counter_ns() - start
                            ids = [s["correlation_id"] for s in receipts]
                            assert got == expected, "conteudo divergente"
                            assert verified and all(s["state"] == "completed" for s in receipts)
                            assert len(set(ids)) == size and not seen.intersection(ids)
                            seen.update(ids)
                            rows.append({"size": size, "round": number, "arm": arm, "elapsed_ns": elapsed,
                                         "calls": len(envelopes), "payload_json_bytes": sum(
                                             len(json.dumps(e, ensure_ascii=False, separators=(",", ":")).encode())
                                             for e in envelopes)})
        with sqlite3.connect(home / "coordination.sqlite") as db:
            pairs = {}
            for cid, decision in db.execute("SELECT correlation_id, decision FROM tool_broker_audit ORDER BY id"):
                pairs.setdefault(cid, []).append(decision)
        audited = {cid for cid, decisions in pairs.items() if decisions == ["allowed", "completed"]}
        assert seen <= audited, "recibo sem par allowed/completed no audit"
    summary = {}
    for size in sizes:
        keyed = {(r["round"], r["arm"]): r for r in rows if r["size"] == size}
        deltas = [keyed[i, "batch"]["elapsed_ns"] - keyed[i, "individual"]["elapsed_ns"] for i in range(ROUNDS)]
        med = {arm: median(r["elapsed_ns"] for r in rows if r["size"] == size and r["arm"] == arm)
               for arm in ("individual", "batch")}
        summary[size] = {
            "individual_median_ms": round(med["individual"] / 1e6, 3),
            "batch_median_ms": round(med["batch"] / 1e6, 3),
            "ratio_reduction_pct": round((1 - med["batch"] / med["individual"]) * 100, 1),
            "paired_delta_median_ms": round(median(deltas) / 1e6, 3),
            "batch_faster_pairs": sum(1 for d in deltas if d < 0),
            "payload_individual_median": median(r["payload_json_bytes"] for r in rows
                                                if r["size"] == size and r["arm"] == "individual"),
            "payload_batch_median": median(r["payload_json_bytes"] for r in rows
                                           if r["size"] == size and r["arm"] == "batch"),
        }
    return {"rounds": ROUNDS, "verified_steps": len(seen), "summary": summary, "rows": rows}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sizes", type=int, nargs="+", default=[2, 3, 4, 5, 6, 7, 8])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = asyncio.run(measure(args.sizes))
    import importlib.metadata as md
    result["environment"] = {"python": sys.version.split()[0], "platform": platform.platform(),
                             "mcp": md.version("mcp")}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(json.dumps({"verified_steps": result["verified_steps"], "summary": result["summary"]}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
