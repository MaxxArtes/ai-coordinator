"""DEF-16 probe (cross-process): N processes, each with its own Store, checkpoint the same
SQLite/WAL database. Shared task contention + private tasks. Checks lost updates,
'database is locked' failures, integrity, and that every reported success is persisted."""
import json, multiprocessing as mp, sqlite3, sys, tempfile, time, collections
from pathlib import Path

def worker(root, task_id, n, q):
    from ai_coordinator.storage import Store
    s = Store(root); ok = []; errs = collections.Counter()
    for _ in range(n):
        try:
            cur = s.task(task_id)["revision"]
            r = s.checkpoint(task_id, cur, {"summary": "x"}); ok.append(r["revision"])
        except Exception as e:  # noqa: BLE001
            errs[type(e).__name__ + ":" + str(e)[:50]] += 1
    s.db.close(); q.put({"task": task_id, "ok": ok, "errors": dict(errs)})

if __name__ == "__main__":
    import ai_coordinator
    from ai_coordinator.storage import Store
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "d"; proj = Path(tmp) / "p"; proj.mkdir()
        s = Store(root); shared = s.new(proj, "shared"); priv = [s.new(proj, f"p{i}") for i in range(4)]; s.db.close()
        q = mp.Queue(); procs = []
        for i in range(4):
            procs.append(mp.Process(target=worker, args=(root, shared["id"], 50, q)))
            procs.append(mp.Process(target=worker, args=(root, priv[i]["id"], 50, q)))
        t0 = time.perf_counter(); [p.start() for p in procs]; res = [q.get(timeout=300) for _ in procs]; [p.join() for p in procs]
        wall = time.perf_counter() - t0
        con = sqlite3.connect(root / "coordination.sqlite"); final = dict(con.execute("SELECT id, revision FROM tasks"))
        integ = con.execute("PRAGMA integrity_check").fetchone()[0]; con.close()
        shared_ok = sorted(r for x in res if x["task"] == shared["id"] for r in x["ok"])
        errs = collections.Counter()
        for x in res:
            for k, v in x["errors"].items(): errs[k] += v
        out = {"ai_coordinator_file": ai_coordinator.__file__, "wall_s": round(wall, 2), "integrity": integ,
               "shared_success_revisions_unique": len(shared_ok) == len(set(shared_ok)),
               "shared_successes": len(shared_ok), "shared_final_revision": final[shared["id"]],
               "lost_update": final[shared["id"]] != 1 + len(shared_ok),
               "private_all_ok": all(final[p["id"]] == 51 for p in priv), "errors": dict(errs),
               "exit_codes": [p.exitcode for p in procs]}
        print(json.dumps(out))
