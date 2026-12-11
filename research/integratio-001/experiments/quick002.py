"""Deterministic Quick 002 runner. No model or provider calls."""
import argparse
import asyncio
from hashlib import sha256
from html import escape
import json
from math import ceil
import os
from pathlib import Path
import random
import sqlite3
from statistics import median
import subprocess
import sys
import tempfile
from time import perf_counter_ns


REPEATS = 24
WINDOW = (210, 218)
ORDER_SEED = 42800
MODES = ("A", "B", "C", "D")
TARGET_NAME = "fixture.txt"


def fingerprint(rows):
    pairs = {}
    for row in rows:
        key = tuple(row[key] for key in ("task_id", "run_id", "correlation_id", "tool_name", "caller_pid"))
        pairs.setdefault(key, []).append(row["decision"])
    return {key[2] for key, phases in pairs.items() if phases == ["allowed", "completed"]}


def fixture():
    return "".join(f"{i:04d} · synthetic fixture observation\n" for i in range(1, 961))


def extract(result, strategy):
    if strategy in ("A", "B"):
        raw = result if strategy == "A" else result["result"]["content"]
        return raw.splitlines()[WINDOW[0]-1:WINDOW[1]]
    candidate = result["result"]
    return candidate["lines"]


def measured(result, elapsed, source, strategy):
    raw = json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode()
    observed = extract(result, strategy)
    expected = source.splitlines()[WINDOW[0]-1:WINDOW[1]]
    if observed != expected:
        raise ValueError((strategy, observed, expected))
    return {"response_json_bytes": len(raw), "source_lines_returned": (
        len((result if strategy == "A" else result["result"]["content"]).splitlines())
        if strategy in ("A", "B") else len(result["result"]["lines"])),
        "elapsed_ns": elapsed, "correlation_id": None if strategy == "A" else result["correlation_id"],
        "expected_sha256": sha256("\n".join(expected).encode()).hexdigest()}


def direct(strategy, workspace, state, source):
    if strategy == "A":
        execute = lambda: (workspace / TARGET_NAME).read_text(encoding="utf-8")
        store = None
    else:
        from ai_coordinator.process import ProcessSupervisor
        from ai_coordinator.storage import Store

        store = Store(root=state, supervisor_key=sha256(os.urandom(32)).hexdigest())
        task = store.new(goal="Deterministic benchmark", project=str(workspace))["id"]
        tool = "workspace_read_file" if strategy == "B" else "workspace_read_lines"
        params = {"path": TARGET_NAME}
        if strategy == "C":
            params.update(start_line=WINDOW[0], end_line=WINDOW[1])
        token = store.tool_broker.token_manager.issue_token(
            task, "quick-002", os.getpid(), workspace, [tool], max_calls=REPEATS+5,
            worker_create_time_ns=ProcessSupervisor.capture_identity(os.getpid()).create_time_ns)
        execute = lambda: store.tool_broker.execute(token, tool, params, caller_pid=os.getpid())
    rows = []
    try:
        for _ in range(REPEATS):
            start = perf_counter_ns()
            result = execute()
            rows.append(measured(result, perf_counter_ns() - start, source, strategy))
        receipts = fingerprint(store.tool_broker.query_audit_log()) if store else set()
        return rows, receipts
    finally:
        if store:
            store.db.close()


async def via_mcp(workspace, state, source):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    parameters = StdioServerParameters(command=sys.executable, args=[
        "-m", "prototypes.mcp_adapter", "--workspace", str(workspace), "--state", str(state)],
        env={"PYTHONPATH": os.environ["PYTHONPATH"]})
    rows = []
    start_session = perf_counter_ns()
    async with stdio_client(parameters) as streams:
        async with ClientSession(*streams) as session:
            await session.initialize()
            await session.list_tools()
            setup_ns = perf_counter_ns() - start_session
            for _ in range(REPEATS):
                start = perf_counter_ns()
                response = await session.call_tool("workspace_read_lines", {"request": {
                    "path": TARGET_NAME, "start_line": WINDOW[0], "end_line": WINDOW[1]}})
                elapsed = perf_counter_ns() - start
                if response.isError:
                    raise RuntimeError("MCP fixture request failed")
                result = response.structuredContent or json.loads(response.content[0].text)
                rows.append(measured(result, elapsed, source, "D"))
    with sqlite3.connect(state / "coordination.sqlite") as db:
        db.row_factory = sqlite3.Row
        receipts = fingerprint(db.execute("SELECT * FROM tool_broker_audit ORDER BY id"))
    return rows, receipts, setup_ns


def worker(strategy):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        workspace, state = root / "workspace", root / "state"
        workspace.mkdir()
        source = fixture()
        (workspace / TARGET_NAME).write_text(source, encoding="utf-8")
        if strategy == "D":
            rows, receipts, setup = asyncio.run(asyncio.wait_for(via_mcp(workspace, state, source), 25))
        else:
            rows, receipts = direct(strategy, workspace, state, source)
            setup = None
    offered = {r["correlation_id"] for r in rows} if strategy != "A" else set()
    if offered != receipts or (strategy != "A" and len(receipts) != REPEATS):
        raise RuntimeError("Execution evidence does not cover the required operations")
    return {"strategy": strategy, "rows": rows, "verified": len(receipts), "mcp_setup_ns": setup,
            "coverage": "fixture_operations_only" if strategy != "A" else "native_fixture",
            "provider_tokens": None, "provider_cost": None, "native_agent": False}


def campaign(stable, alpha, destination):
    destination.mkdir(parents=True, exist_ok=True)
    order = list(MODES)
    random.Random(ORDER_SEED).shuffle(order)
    results = {}
    for arm in order:
        source = (stable if arm == "B" else alpha).resolve() / "src"
        env = {**os.environ, "PYTHONPATH": str(source)}
        output = subprocess.check_output([sys.executable, "-m", "experiments.quick002",
                                          "--worker", arm], env=env, timeout=45)
        results[arm] = json.loads(output)
    summary = []
    for arm in MODES:
        result = results[arm]
        times = sorted(row["elapsed_ns"] for row in result["rows"])
        summary.append({"arm": arm, "approved": len(times), "verified": result["verified"],
                        "median_ms": median(times)/1e6, "p95_ms": times[ceil(.95*len(times))-1]/1e6,
                        "payload_bytes": median(r["response_json_bytes"] for r in result["rows"]),
                        "source_lines": median(r["source_lines_returned"] for r in result["rows"])})
    target = destination / "quick002.json"
    target.write_text(json.dumps({"order": order, "seed": ORDER_SEED, "summary": summary,
                                  "arms": results}, indent=2) + "\n", encoding="utf-8")
    columns = ("arm", "approved", "verified", "median_ms", "p95_ms", "payload_bytes", "source_lines")
    body = "".join("<tr>" + "".join("<td>" + escape(str(row[k])) + "</td>" for k in columns)
                   + "</tr>" for row in summary)
    report = ('<!doctype html><html lang="pt-BR"><meta charset="utf-8">'
              '<meta name="viewport" content="width=device-width"><title>Quick Benchmark 002</title>'
              '<h1>Quick Benchmark 002</h1><p>Fixture determinística de leitura. A = Python nativo, '
              'B = ToolBroker 0.6.1, C = ToolBroker 0.7.0a1, D = 0.7.0a1 por MCP. '
              'Bytes da resposta JSON reserializada. Tokens, custo de provedor e '
              'isolamento de agentes reais sem medição.</p><table><thead><tr>'
              + "".join("<th>" + k + "</th>" for k in columns) + "</tr></thead><tbody>"
              + body + "</tbody></table></html>")
    (destination / "quick002.html").write_text(report, encoding="utf-8")
    print(json.dumps(summary, indent=2))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", choices=MODES)
    parser.add_argument("--stable", type=Path)
    parser.add_argument("--alpha", type=Path)
    parser.add_argument("--output", type=Path, default=Path("experiments/results"))
    args = parser.parse_args()
    if args.worker:
        print(json.dumps(worker(args.worker)))
    elif args.stable and args.alpha:
        campaign(args.stable, args.alpha, args.output)
    else:
        parser.error("--stable and --alpha are required for a campaign")


if __name__ == "__main__":
    main()
