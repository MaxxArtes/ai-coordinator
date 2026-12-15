"""DEF-17 probe: closing the Store's shared SQLite connection while other threads checkpoint.
Records per call whether the reported outcome matches what SQLite holds afterwards."""
import json, sys, tempfile, threading, time, sqlite3
from pathlib import Path
import ai_coordinator
from ai_coordinator import storage as st

def run(close_with_lock: bool, readers: int = 0):
    with tempfile.TemporaryDirectory(prefix="cx_def17_") as tmp:
        root = Path(tmp) / "d"; proj = Path(tmp) / "p"; proj.mkdir()
        s = st.Store(root); tasks = [s.new(proj, f"t{i}") for i in range(4)]
        log, stop = [], threading.Event()
        def w(t):
            rev = t["revision"]
            while not stop.is_set():
                try:
                    r = s.checkpoint(t["id"], rev, {"summary": f"r{rev}"}); rev = r["revision"]; log.append((t["id"], rev, "ok"))
                except Exception as e:  # noqa: BLE001
                    log.append((t["id"], rev + 1, type(e).__name__)); break
        rerr = {}
        def r(t):
            while not stop.is_set():
                try:
                    s.task(t["id"])
                except Exception as e:  # noqa: BLE001
                    rerr[type(e).__name__] = rerr.get(type(e).__name__, 0) + 1; break
        th = [threading.Thread(target=w, args=(t,)) for t in tasks] + [threading.Thread(target=r, args=(tasks[i % 4],)) for i in range(readers)]
        [x.start() for x in th]
        time.sleep(0.3)
        if close_with_lock == "none":
            pass
        elif close_with_lock == "store_close":
            s.close()
        elif close_with_lock:
            with s._lock:
                s.db.close()
        else:
            s.db.close()
        stop.set(); [x.join(5) for x in th]
        if close_with_lock == "none":
            s.db.close()
        con = sqlite3.connect(root / "coordination.sqlite")
        final = {r[0]: r[1] for r in con.execute("SELECT id, revision FROM tasks")}
        integrity = con.execute("PRAGMA integrity_check").fetchone()[0]; con.close()
        ambiguous = [e for e in log if e[2] != "ok" and final.get(e[0]) == e[1]]
        lost = [e for e in log if e[2] == "ok" and final.get(e[0], 0) < e[1]]
        errs = {}
        for e in log:
            if e[2] != "ok": errs[e[2]] = errs.get(e[2], 0) + 1
        return {"close_with_store_lock": close_with_lock, "ok_calls": sum(1 for e in log if e[2] == "ok"),
                "errors": errs, "failure_reported_but_committed": len(ambiguous), "success_reported_but_lost": len(lost),
                "integrity": integrity, "readers": readers, "reader_errors": rerr}

if __name__ == "__main__":
    # usage: def17_close_lab.py MODE READERS  (MODE: unlocked|locked|store_close); one run per process
    mode = {"unlocked": False, "locked": True, "store_close": "store_close", "none": "none"}[sys.argv[1]]
    out = {"ai_coordinator_file": ai_coordinator.__file__, "run": run(mode, int(sys.argv[2]))}
    print(json.dumps(out))
