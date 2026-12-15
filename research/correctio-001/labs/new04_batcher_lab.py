"""NEW-04 lab: individual telemetry writes vs prototype batcher on alpha.2 Store."""
import json, os, resource, statistics, subprocess, sys, tempfile, textwrap, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "prototypes"))
import ai_coordinator
from ai_coordinator.storage import Store
from telemetry_batcher import TelemetryBatcher

N = 2000
def rec(tid, i):
    return {"task_id": tid, "run_id": f"run{i}", "provider": "synthetic", "model_name": "synthetic-model",
            "tool_calls_count": i % 7, "success": True, "metadata": {"i": i}}
def pct(xs, p):
    xs = sorted(xs); return round(xs[min(len(xs) - 1, int(p / 100 * len(xs)))] * 1000, 4)
def cpu():
    r = resource.getrusage(resource.RUSAGE_SELF); return r.ru_utime + r.ru_stime
def count(s):
    # own read-only connection: polling the Store's shared connection from another thread
    # collides with the batcher thread (DEF-16/17) and corrupts the measurement
    import sqlite3
    con = sqlite3.connect(f"file:{s.root / 'coordination.sqlite'}?mode=ro", uri=True)
    try:
        return con.execute("SELECT COUNT(*) FROM cognitive_telemetry").fetchone()[0]
    finally:
        con.close()
def fresh(tmp, name):
    root = Path(tmp) / name; proj = Path(tmp) / (name + "_p"); proj.mkdir()
    s = Store(root); return s, s.new(proj, name)["id"]

out = {"ai_coordinator_file": ai_coordinator.__file__, "N": N}
with tempfile.TemporaryDirectory() as tmp:
    s, tid = fresh(tmp, "ind"); lat = []; c0 = cpu(); t0 = time.perf_counter()
    for i in range(N):
        a = time.perf_counter(); s.record_cognitive_telemetry(rec(tid, i)); lat.append(time.perf_counter() - a)
    out["individual"] = {"wall_s": round(time.perf_counter() - t0, 3), "cpu_s": round(cpu() - c0, 3),
                         "p50_ms": pct(lat, 50), "p99_ms": pct(lat, 99), "persisted": count(s)}
    s.db.close()

    for mb in (16, 64, 256):
        s, tid = fresh(tmp, f"b{mb}"); b = TelemetryBatcher(s, max_batch=mb, max_delay=0.25); lat = []; c0 = cpu(); t0 = time.perf_counter()
        for i in range(N):
            a = time.perf_counter(); b.submit(rec(tid, i)); lat.append(time.perf_counter() - a)
        st = b.close(); wall = time.perf_counter() - t0
        out[f"batched_{mb}"] = {"wall_s_until_durable": round(wall, 3), "cpu_s": round(cpu() - c0, 3),
                                "submit_p50_ms": pct(lat, 50), "submit_p99_ms": pct(lat, 99), "persisted": count(s), "stats": st}
        s.db.close()

    s, tid = fresh(tmp, "sparse"); b = TelemetryBatcher(s, max_batch=64, max_delay=0.25); waits = []
    for i in range(5):
        before = count(s); a = time.perf_counter(); b.submit(rec(tid, i))
        while count(s) == before: time.sleep(0.005)
        waits.append(round(time.perf_counter() - a, 3)); time.sleep(0.4)
    b.close(); out["sparse_time_to_durable_s"] = waits; s.db.close()

    s, tid = fresh(tmp, "transient"); fails = {"n": 5}
    def flaky(batch, _s=s):
        if fails["n"] > 0:
            fails["n"] -= 1; raise OSError("synthetic disk error")
        with _s.transaction():
            for r in batch: _s.record_cognitive_telemetry(r)
    b = TelemetryBatcher(s, max_batch=64, max_delay=0.05, max_retries=6, persist=flaky)
    for i in range(500): b.submit(rec(tid, i))
    out["transient_failure"] = {"stats": b.close(), "persisted": count(s), "expected": 500}; s.db.close()

    s, tid = fresh(tmp, "hard"); spool = Path(tmp) / "spool.jsonl"
    def broken(batch): raise OSError("synthetic persistent failure")
    b = TelemetryBatcher(s, max_batch=64, max_delay=0.05, max_retries=2, persist=broken, spool_path=spool)
    for i in range(300): b.submit(rec(tid, i))
    st1 = b.close(); b2 = TelemetryBatcher(s, spool_path=spool); rec_n = b2.recover_spool(); st2 = b2.close()
    out["persistent_failure_then_recovery"] = {"first": st1, "recovered": rec_n, "persisted": count(s), "expected": 300}; s.db.close()

    s, tid = fresh(tmp, "bp")
    def slow(batch, _s=s):
        time.sleep(0.05)
        with _s.transaction():
            for r in batch: _s.record_cognitive_telemetry(r)
    b = TelemetryBatcher(s, max_batch=32, max_delay=0.05, max_pending=100, persist=slow); lat = []
    for i in range(2000):
        a = time.perf_counter(); b.submit(rec(tid, i)); lat.append(time.perf_counter() - a)
    st = b.close(); out["backpressure"] = {"submit_max_ms": pct(lat, 100), "stats": st, "persisted": count(s),
                                           "accounted": st.get("persisted", 0) + st.get("dropped", 0) + st.get("spilled", 0)}
    s.db.close()

    child = textwrap.dedent(f'''
        import sys, os; sys.path.insert(0, {str(HERE.parent / "prototypes")!r})
        from pathlib import Path
        from ai_coordinator.storage import Store
        from telemetry_batcher import TelemetryBatcher
        s = Store(Path(sys.argv[1])); tid = sys.argv[2]
        b = TelemetryBatcher(s, max_batch=64, max_delay=0.25, max_pending=4096)
        for i in range(1000):
            b.submit({{"task_id": tid, "run_id": f"o{{i}}", "provider": "synthetic"}})
            if i % 20 == 0:
                b.submit({{"task_id": tid, "run_id": f"crit{{i}}", "provider": "synthetic"}}, kind="budget")
        os._exit(0)  # abrupt: no close(), no flush
    ''')
    s, tid = fresh(tmp, "kill"); root = s.root; s.db.close()
    subprocess.run([sys.executable, "-c", child, str(root), tid], check=True)
    s = Store(root)
    crit = s.db.execute("SELECT COUNT(*) FROM cognitive_telemetry WHERE run_id LIKE 'crit%'").fetchone()[0]
    obs = s.db.execute("SELECT COUNT(*) FROM cognitive_telemetry WHERE run_id LIKE 'o%'").fetchone()[0]
    out["abrupt_exit"] = {"critical_persisted": crit, "critical_expected": 50, "observational_persisted": obs,
                          "observational_lost": 1000 - obs, "loss_bound_max_pending": 4096}
    s.db.close()
print(json.dumps(out, indent=1))
