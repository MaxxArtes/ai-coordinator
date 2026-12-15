"""DEF-14 probe: bridge calls while other threads use the same Store.

Checks: dedup by operation_key holds, calls_made equals executed operations, no call is
charged without a record, and errors seen by the bridge thread and by store users."""
import collections, json, os, sys, tempfile, threading, time
from pathlib import Path
from unittest.mock import patch
import ai_coordinator
from ai_coordinator import bridge
from ai_coordinator.storage import Store

SOURCE = "import os\n\nclass Alpha:\n    def run(self):\n        return 1\n"

def self_executor():
    pid = os.getpid()
    return {"kind": "claude_code", "pid": pid, "create_time_ns": bridge.creation_time_ns(pid),
            "name": "python", "chain": ["python"], "verified": True}

def run(store_load: bool, seconds=1.0):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, patch.dict(os.environ, {bridge.FEATURE_FLAG: "1"}):
        base = Path(tmp); proj = base / "p"; proj.mkdir(); (proj / "mod.py").write_text(SOURCE)
        store = Store(root=base / "c", supervisor_key="synthetic-correctio-key-0123456789")
        task = store.new(str(proj), "bridge lab"); others = [store.new(str(proj), f"o{i}") for i in range(3)]
        sess = bridge.open_session(store, task_id=task["id"], revision=task["revision"], purpose="lab",
                                   executor_kind="claude_code", ttl_seconds=600, max_calls=1000)
        rt = bridge.BridgeRuntime(store, sess["session_id"], role="mcp", observe=self_executor)
        errs = collections.Counter(); results = collections.Counter(); stop = threading.Event()
        keys = [f"k{i % 20}" for i in range(400)]
        def caller(part):
            for k in part:
                if stop.is_set(): return
                try:
                    r = rt.call("workspace_read_lines", {"path": "mod.py", "start_line": 1, "end_line": 2}, operation_key=k)
                    results[r["status"]] += 1
                except Exception as e:  # noqa: BLE001
                    errs["bridge " + type(e).__name__ + ":" + str(e)[:50]] += 1
        def loader(t):
            rev = t["revision"]
            while not stop.is_set():
                try:
                    rev = store.checkpoint(t["id"], rev, {"summary": "x"})["revision"]; store.task(t["id"])
                except Exception as e:  # noqa: BLE001
                    errs["store " + type(e).__name__ + ":" + str(e)[:50]] += 1
                    try: rev = store.task(t["id"])["revision"]
                    except Exception: pass
        th = [threading.Thread(target=caller, args=(keys[i::4],)) for i in range(4)]
        if store_load:
            th += [threading.Thread(target=loader, args=(t,)) for t in others]
        [x.start() for x in th]
        for x in th[:4]: x.join(60)
        stop.set(); [x.join(10) for x in th]
        row = store.db.execute("SELECT calls_made FROM bridge_sessions WHERE session_id=?", (sess["session_id"],)).fetchone()
        ops = store.db.execute("SELECT COUNT(*), COUNT(DISTINCT operation_key), SUM(state='completed') FROM bridge_operations WHERE session_id=?", (sess["session_id"],)).fetchone()
        return {"store_load": store_load, "results": dict(results), "errors": dict(errs),
                "calls_made": row[0], "operations": ops[0], "distinct_keys": ops[1], "completed": ops[2],
                "charged_without_record": row[0] - ops[0]}

if __name__ == "__main__":
    print(json.dumps({"ai_coordinator_file": ai_coordinator.__file__, "run": run(sys.argv[1] == "load")}))
