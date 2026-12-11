"""Split the local cost of the bridge into per-session and per-operation parts (EFFICIENCY 002).

No model is called. Measures, on one machine:
  per session : MCP server spawn + initialize, tools/list, first call (Store open + attach)
  per operation: plain Python read, ToolBroker.execute (authorization + audit),
                 bridge call in-process, bridge call over MCP stdio
  context bytes: tools/list JSON (bridge vs task tools), server instructions,
                 response payload with full vs compact receipt
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile
from time import perf_counter_ns

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
os.environ["AI_COORDINATOR_EXPERIMENTAL_BRIDGE"] = "1"

from ai_coordinator import bridge  # noqa: E402
from ai_coordinator.storage import Store  # noqa: E402

N = 40
RANGE = {"path": "fixture.txt", "start_line": 101, "end_line": 106}


def ms(values):
    return round(median(values) / 1e6, 3)


def compact_bytes(obj) -> int:
    return len(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode())


def structured(result):
    data = getattr(result, "structured_content", None) or getattr(result, "structuredContent", None)
    if isinstance(data, dict):
        return data.get("result", data) if set(data) == {"result"} else data
    return json.loads(result.content[0].text)


def local_costs(project: Path, home: Path) -> dict:
    lines = (project / "fixture.txt").read_text(encoding="utf-8").splitlines()
    native = []
    for _ in range(N):
        t = perf_counter_ns()
        with open(project / "fixture.txt", encoding="utf-8") as handle:
            _ = [line for index, line in enumerate(handle, 1) if 101 <= index <= 106]
        native.append(perf_counter_ns() - t)
    store = Store(home)
    task = store.new(str(project), "cost breakdown")
    token = store.tool_broker.token_manager.issue_token(task["id"], "cost", os.getpid(), project,
                                                        ["workspace_read_lines"], max_calls=N + 5)
    broker = []
    for _ in range(N):
        t = perf_counter_ns()
        store.tool_broker.execute(token, "workspace_read_lines", dict(RANGE), caller_pid=os.getpid())
        broker.append(perf_counter_ns() - t)
    session = bridge.open_session(store, task_id=task["id"], revision=task["revision"], purpose="cost",
                                  executor_kind="any", max_calls=3 * N + 10)
    pid = os.getpid()
    me = lambda: {"kind": "unknown", "pid": pid, "create_time_ns": bridge.creation_time_ns(pid),
                  "name": "python", "chain": [], "verified": True}
    runtime = bridge.BridgeRuntime(store, session["session_id"], observe=me)
    t = perf_counter_ns()
    runtime.attach()
    attach_ns = perf_counter_ns() - t
    full, compact = [], []
    sample_full = sample_compact = None
    for _ in range(N):
        t = perf_counter_ns()
        sample_full = runtime.call("workspace_read_lines", dict(RANGE))
        full.append(perf_counter_ns() - t)
    runtime.receipt_mode = "compact"
    for _ in range(N):
        t = perf_counter_ns()
        sample_compact = runtime.call("workspace_read_lines", dict(RANGE))
        compact.append(perf_counter_ns() - t)
    store.db.close()
    data_bytes = compact_bytes(sample_full["result"])
    return {
        "per_operation_ms": {"native_python_read": ms(native), "broker_execute": ms(broker),
                             "bridge_call_full_receipt": ms(full), "bridge_call_compact_receipt": ms(compact)},
        "per_session_ms": {"attach_in_process": round(attach_ns / 1e6, 3)},
        "payload_bytes": {"data_only": data_bytes,
                          "response_full_receipt": compact_bytes(sample_full),
                          "response_compact_receipt": compact_bytes(sample_compact),
                          "receipt_full": compact_bytes(sample_full["receipt"]),
                          "receipt_compact": compact_bytes(sample_compact["receipt"])},
        "expected_lines": lines[100:106] == sample_full["result"]["lines"],
    }


async def mcp_costs(project: Path, home: Path, rounds: int) -> dict:
    def cli(*args):
        env = {**os.environ, "PYTHONPATH": str(REPO / "src")}
        out = subprocess.run([sys.executable, "-m", "ai_coordinator", "--root", str(home), *args],
                             capture_output=True, text=True, env=env, check=True)
        return json.loads(out.stdout)
    task = cli("new", "--project", str(project), "--goal", "mcp cost")
    samples = {"spawn_initialize": [], "list_tools": [], "first_call": [], "next_call": []}
    listing = None
    for _ in range(rounds):
        session = cli("bridge", "open", "--task", task["id"], "--revision", str(task["revision"]),
                      "--purpose", "mcp cost", "--executor-kind", "any", "--max-calls", "50")
        params = StdioServerParameters(command=sys.executable, args=["-m", "ai_coordinator.mcp_server"],
                                       env={**os.environ, "PYTHONPATH": str(REPO / "src"),
                                            "AI_COORDINATOR_BRIDGE_SESSION": session["session_id"],
                                            "AI_COORDINATOR_HOME": str(home)})
        t = perf_counter_ns()
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as client:
                info = await client.initialize()
                samples["spawn_initialize"].append(perf_counter_ns() - t)
                t = perf_counter_ns()
                listing = await client.list_tools()
                samples["list_tools"].append(perf_counter_ns() - t)
                t = perf_counter_ns()
                structured(await client.call_tool("workspace_read_lines", dict(RANGE)))
                samples["first_call"].append(perf_counter_ns() - t)
                inner = []
                for _ in range(10):
                    t = perf_counter_ns()
                    structured(await client.call_tool("workspace_read_lines", dict(RANGE)))
                    inner.append(perf_counter_ns() - t)
                samples["next_call"].append(median(inner))
                instructions = getattr(info, "instructions", None) or ""
    tools = listing.tools if hasattr(listing, "tools") else listing
    sizes = {t.name: compact_bytes(t.model_dump(by_alias=True, exclude_none=True)) for t in tools}
    bridge_names = {"bridge_status", "workspace_read_lines", "workspace_python_symbols", "read_batch"}
    return {
        "per_session_ms": {k: ms(v) for k, v in samples.items() if k != "next_call"},
        "per_operation_ms": {"mcp_bridge_call": ms(samples["next_call"])},
        "rounds": rounds,
        "context_bytes": {"instructions": len(instructions.encode()),
                          "bridge_tools": sum(v for k, v in sizes.items() if k in bridge_names),
                          "task_tools": sum(v for k, v in sizes.items() if k not in bridge_names),
                          "per_tool": sizes},
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rounds", type=int, default=8)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        project = Path(tmp) / "project"
        project.mkdir()
        (project / "fixture.txt").write_text(
            "\n".join(f"line {i:04d} " + "abcdefghij" * 3 for i in range(1, 1001)) + "\n", encoding="utf-8")
        result = {"local": local_costs(project, Path(tmp) / "home-local"),
                  "mcp": asyncio.run(mcp_costs(project, Path(tmp) / "home-mcp", args.rounds)),
                  "samples_per_operation": N}
    import importlib.metadata as md
    import platform
    result["environment"] = {"python": sys.version.split()[0], "platform": platform.platform(), "mcp": md.version("mcp")}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "environment"}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
