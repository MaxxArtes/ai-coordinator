"""NEW-03 lab: checkpoint committed in SQLite but reported as failure; stale mirror overwrite.

python -I new03_checkpoint_lab.py --json OUT
Windows sharing violations are SIMULATED by making the mirror's replace raise PermissionError(13).
"""
from __future__ import annotations
import argparse, json, os, sys, tempfile, threading, time
from pathlib import Path
import ai_coordinator
from ai_coordinator import storage as st


def mk(tmp):
    root = Path(tmp) / "data"; proj = Path(tmp) / "proj"; proj.mkdir(exist_ok=True)
    s = st.Store(root); t = s.new(proj, "Tarefa NEW-03"); return s, t, root


def disk_rev(root, tid):
    return json.loads((root / "tasks" / tid / "state.json").read_text(encoding="utf-8"))["revision"]


def scenario_mirror_failure():
    out = {}
    with tempfile.TemporaryDirectory(prefix="cx_new03a_") as tmp:
        s, t, root = mk(tmp)
        orig_replace = Path.replace
        calls = {"n": 0}
        def failing_replace(self, target):
            if str(target).endswith("state.json") and calls["n"] == 0:
                calls["n"] += 1
                raise PermissionError(13, "simulated Windows sharing violation (WinError 32)", str(target))
            return orig_replace(self, target)
        Path.replace = failing_replace
        try:
            try:
                r = s.checkpoint(t["id"], t["revision"], {"summary": "primeira"})
                out["first_call"] = {"reported": "success", "revision": r["revision"], "mirror_status": r.get("mirror_status")}
            except Exception as e:  # noqa: BLE001
                out["first_call"] = {"reported": f"FAILURE {type(e).__name__}"}
        finally:
            Path.replace = orig_replace
        db_rev = s.db.execute("SELECT revision FROM tasks WHERE id=?", (t["id"],)).fetchone()[0]
        out["db_revision_after_first_call"] = db_rev
        out["committed_but_reported_failure"] = out["first_call"]["reported"].startswith("FAILURE") and db_rev == t["revision"] + 1
        try:
            s.checkpoint(t["id"], t["revision"], {"summary": "primeira"}); out["client_retry_same_revision"] = "accepted (DUPLICATE)"
        except Exception as e:  # noqa: BLE001
            out["client_retry_same_revision"] = f"{type(e).__name__}: {e}"
        out["disk_revision"] = disk_rev(root, t["id"])
        s.db.close()
    return out


def scenario_stale_overwrite(delay=0.3):
    out = {}
    with tempfile.TemporaryDirectory(prefix="cx_new03b_") as tmp:
        sa, t, root = mk(tmp); sb = st.Store(root)
        orig_mirror = st.Store.mirror
        def slow_mirror(self, value):
            if self is sa:
                time.sleep(delay)
            return orig_mirror(self, value)
        st.Store.mirror = slow_mirror
        res = {}
        try:
            def a():
                res["a"] = sa.checkpoint(t["id"], t["revision"], {"summary": "A"})["revision"]
            th = threading.Thread(target=a); th.start(); time.sleep(delay / 3)
            res["b"] = sb.checkpoint(t["id"], t["revision"] + 1, {"summary": "B"})["revision"]
            th.join()
        finally:
            st.Store.mirror = orig_mirror
        out["a_committed_rev"] = res.get("a"); out["b_committed_rev"] = res.get("b")
        out["db_revision"] = sa.db.execute("SELECT revision FROM tasks WHERE id=?", (t["id"],)).fetchone()[0]
        out["disk_revision"] = disk_rev(root, t["id"])
        out["old_revision_overwrote_new"] = out["disk_revision"] < out["db_revision"]
        sa.db.close(); sb.db.close()
    return out


def scenario_concurrent_checkpoints(n=8):
    """n stores race on the same revision: exactly one must win; mirror must end on the DB revision."""
    with tempfile.TemporaryDirectory(prefix="cx_new03c_") as tmp:
        s, t, root = mk(tmp); res = []
        def w(k):
            ls = st.Store(root)
            try:
                ls.checkpoint(t["id"], t["revision"], {"summary": f"w{k}"}); res.append("ok")
            except Exception as e:  # noqa: BLE001
                res.append(type(e).__name__)
            finally:
                ls.db.close()
        th = [threading.Thread(target=w, args=(k,)) for k in range(n)]; [x.start() for x in th]; [x.join() for x in th]
        dbr = s.db.execute("SELECT revision FROM tasks WHERE id=?", (t["id"],)).fetchone()[0]
        out = {"results": {r: res.count(r) for r in set(res)}, "db_revision": dbr, "disk_revision": disk_rev(root, t["id"])}
        s.db.close(); return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--json"); a = ap.parse_args()
    out = {"ai_coordinator_file": ai_coordinator.__file__, "python": sys.version.split()[0], "platform": sys.platform,
           "mirror_failure": scenario_mirror_failure(), "stale_overwrite": [scenario_stale_overwrite() for _ in range(5)],
           "concurrent_same_revision": scenario_concurrent_checkpoints()}
    txt = json.dumps(out, indent=1, ensure_ascii=False)
    if a.json: open(a.json, "w").write(txt)
    print(txt)
