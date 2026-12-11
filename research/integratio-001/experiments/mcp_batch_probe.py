"""Compare batch and individual MCP requests for identical bounded reads."""
import asyncio
import json
import os
from pathlib import Path
import sqlite3
from statistics import median
import sys
import tempfile
from time import perf_counter_ns

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from experiments.quick002 import fingerprint, fixture, TARGET_NAME


ROUNDS = 12
RANGES = ((3, 8), (41, 46), (93, 98), (181, 186), (375, 380), (784, 789))


async def run():
    with tempfile.TemporaryDirectory() as tmp:
        workspace = Path(tmp) / "workspace"
        state = Path(tmp) / "state"
        workspace.mkdir()
        source = fixture()
        (workspace / TARGET_NAME).write_text(source, encoding="utf-8")
        expected = [source.splitlines()[lo-1:hi] for lo, hi in RANGES]
        plan = [{"path": TARGET_NAME, "start_line": lo, "end_line": hi} for lo, hi in RANGES]
        args = ["-m", "prototypes.mcp_adapter", "--workspace", str(workspace),
                "--state", str(state)]
        params = StdioServerParameters(command=sys.executable, args=args,
                                       env={"PYTHONPATH": os.environ["PYTHONPATH"]})
        records = []
        receipts = set()
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as client:
                await client.initialize()
                await client.list_tools()
                for number in range(ROUNDS):
                    arms = ["individual", "batch"] if number % 2 == 0 else ["batch", "individual"]
                    for arm in arms:
                        start = perf_counter_ns()
                        if arm == "batch":
                            response = await client.call_tool("read_batch", {"requests": plan})
                            aggregate = payload(response)
                            assert aggregate["status"] == "success"
                            envelopes = [aggregate]
                            steps = aggregate["completed"]
                        else:
                            steps = []
                            for query in plan:
                                response = await client.call_tool("workspace_read_lines", {"request": query})
                                steps.append(payload(response))
                            envelopes = steps
                        elapsed = perf_counter_ns() - start
                        assert [step["result"]["lines"] for step in steps] == expected
                        ids = {step["correlation_id"] for step in steps}
                        assert len(ids) == len(plan) and not receipts.intersection(ids)
                        receipts.update(ids)
                        records.append({"round": number, "arm": arm,
                                        "elapsed_ns": elapsed, "calls": len(envelopes),
                                        "payload_json_bytes": sum(len(json.dumps(row, ensure_ascii=False,
                                                 separators=(",", ":")).encode()) for row in envelopes),
                                        "receipts": sorted(ids)})
        with sqlite3.connect(state / "coordination.sqlite") as db:
            db.row_factory = sqlite3.Row
            persisted = fingerprint(db.execute("SELECT * FROM tool_broker_audit ORDER BY id"))
        assert len(receipts) == 2 * ROUNDS * len(plan) and receipts == persisted
        keyed = {(r["round"], r["arm"]): r["elapsed_ns"] for r in records}
        deltas = [keyed[i, "batch"] - keyed[i, "individual"] for i in range(ROUNDS)]
        return {"rounds": ROUNDS, "verified_steps": len(receipts), "rows": records,
                "batch_minus_individual_ns": {"min": min(deltas), "median": median(deltas),
                                               "max": max(deltas)},
                "summary": {arm: {key: median(r[key] for r in records if r["arm"] == arm)
                                  for key in ("elapsed_ns", "calls", "payload_json_bytes")}
                            for arm in ("individual", "batch")}}


def payload(response):
    if response.isError:
        raise RuntimeError("MCP fixture call failed")
    return response.structuredContent or json.loads(response.content[0].text)


if __name__ == "__main__":
    print(json.dumps(asyncio.run(asyncio.wait_for(run(), 30)), indent=2))
