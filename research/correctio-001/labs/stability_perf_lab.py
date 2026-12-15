"""Stability/performance lab: per-operation latency under 1/8/32 threads, long-session growth.
Run once per implementation (PYTHONPATH selects alpha.2 or the patched copy)."""
import json, os, resource, sys, tempfile, threading, time, gc
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import ai_coordinator
from ai_coordinator import bridge, tool_broker as tb
from ai_coordinator.storage import Store

def pct(xs, p):
    xs = sorted(xs); return round(xs[min(len(xs) - 1, int(p / 100 * len(xs)))] * 1000, 3) if xs else None

def rss_kib():
    for l in open("/proc/self/status"):
        if l.startswith("VmRSS"): return int(l.split()[1])

def fds():
    return len(os.listdir("/proc/self/fd"))

def self_executor():
    pid = os.getpid()
    return {"kind": "claude_code", "pid": pid, "create_time_ns": bridge.creation_time_ns(pid),
            "name": "python", "chain": ["python"], "verified": True}

def setup(tmp):
    base = Path(tmp); proj = base / "p"; proj.mkdir()
    for i in range(200):
        (proj / f"m{i}.py").write_text(f"def f{i}(x):\n    return x + {i}  # ação\n" * 40)
    store = Store(root=base / "c", supervisor_key="synthetic-correctio-key-0123456789")
    tasks = [store.new(str(proj), f"t{i}") for i in range(32)]
    return base, proj, store, tasks

def load(threads, ops_per_thread=150):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, patch.dict(os.environ, {bridge.FEATURE_FLAG: "1"}):
        base, proj, store, tasks = setup(tmp)
        sess = bridge.open_session(store, task_id=tasks[0]["id"], revision=tasks[0]["revision"], purpose="perf",
                                   executor_kind="claude_code", ttl_seconds=3600, max_calls=2000)
        rt = bridge.BridgeRuntime(store, sess["session_id"], role="mcp", observe=self_executor)
        ctx = SimpleNamespace(project_root=str(proj), sandbox_root=None, coordinator_private_dir=None)
        lat = {"checkpoint": [], "task_read": [], "bridge_call": [], "search": []}; errors = {}
        lock = threading.Lock()
        def worker(k):
            t = tasks[1 + (k % 31)]; rev = t["revision"]
            for i in range(ops_per_thread):
                op = ("checkpoint", "task_read", "bridge_call", "search")[i % 4]
                a = time.perf_counter()
                try:
                    if op == "checkpoint":
                        rev = store.checkpoint(t["id"], rev, {"summary": f"{k}-{i}"})["revision"]
                    elif op == "task_read":
                        store.task(t["id"])
                    elif op == "bridge_call":
                        rt.call("workspace_read_lines", {"path": "m1.py", "start_line": 1, "end_line": 2})
                    else:
                        tb._builtin_workspace_search(ctx, {"pattern": "return x + 7", "max_matches": 20})
                    d = time.perf_counter() - a
                    with lock: lat[op].append(d)
                except Exception as e:  # noqa: BLE001
                    with lock: errors[f"{op}:{type(e).__name__}"] = errors.get(f"{op}:{type(e).__name__}", 0) + 1
                    if op == "checkpoint":
                        try: rev = store.task(t["id"])["revision"]
                        except Exception: pass
        th = [threading.Thread(target=worker, args=(k,)) for k in range(threads)]
        a = time.perf_counter(); [x.start() for x in th]; [x.join() for x in th]; wall = time.perf_counter() - a
        return {"threads": threads, "wall_s": round(wall, 3), "errors": errors,
                **{op: {"n": len(v), "p50_ms": pct(v, 50), "p95_ms": pct(v, 95), "p99_ms": pct(v, 99), "max_ms": pct(v, 100)} for op, v in lat.items()}}

def growth(total=20000):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        base, proj, store, tasks = setup(tmp); t = tasks[0]; rev = t["revision"]; samples = []
        gc.collect(); start = (rss_kib(), fds(), threading.active_count())
        for i in range(total):
            rev = store.checkpoint(t["id"], rev, {"summary": f"s{i}"})["revision"]
            if i % 7 == 0: store.task(t["id"])
            if i % 4000 == 0 or i == total - 1:
                gc.collect()
                wal = base / "c" / "coordination.sqlite-wal"
                samples.append({"op": i, "rss_kib": rss_kib(), "fds": fds(), "threads": threading.active_count(),
                                "wal_bytes": wal.stat().st_size if wal.exists() else 0,
                                "db_bytes": (base / "c" / "coordination.sqlite").stat().st_size,
                                "files_in_data_dir": sum(len(f) for _, _, f in os.walk(base / "c"))})
        return {"start": {"rss_kib": start[0], "fds": start[1], "threads": start[2]}, "samples": samples}

if __name__ == "__main__":
    reps = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    out = {"ai_coordinator_file": ai_coordinator.__file__, "python": sys.version.split()[0], "cpus": os.cpu_count(),
           "loads": {str(n): [load(n) for _ in range(reps)] for n in (1, 8, 32)}, "growth": growth()}
    print(json.dumps(out))
