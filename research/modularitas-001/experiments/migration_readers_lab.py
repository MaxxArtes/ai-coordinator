"""M29 · Read-only readers while the alpha.2 Core migrates a 0.5.1 database, and the schema guard
against an older epoch (a read-only reader cannot migrate). Temporary state only."""
import json
import multiprocessing as mp
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parents[1]


def reader(alpha, root, tid, seconds, q):
    sys.path[:0] = [str(alpha / "src"), str(HERE)]
    from prototypes.readonly_query import open_readonly
    ok, errors, revs = 0, [], set()
    end = time.time() + seconds
    while time.time() < end:
        try:
            s = open_readonly(root)
            revs.add(s.task(tid)["revision"])
            s.db.close()
            ok += 1
        except Exception as err:  # noqa: BLE001
            errors.append(f"{type(err).__name__}: {str(err)[:70]}")
    q.put(dict(ok=ok, errors=len(errors), kinds=sorted(set(errors))[:3], revisions=sorted(revs)))


def signature(root):
    con = sqlite3.connect((root / "coordination.sqlite").as_uri() + "?mode=ro", uri=True)
    try:
        rows = con.execute("SELECT type,name,sql FROM sqlite_master ORDER BY type,name").fetchall()
        tables = sum(1 for r in rows if r[0] == "table")
        from hashlib import sha256
        return dict(tables=tables, schema_sha256=sha256(repr(rows).encode()).hexdigest()[:16])
    finally:
        con.close()


def execute(alpha, old):
    out = {}
    with tempfile.TemporaryDirectory(prefix="modularitas-m29-") as tmp:
        root = Path(tmp) / "state"
        env = dict(PATH="/usr/bin:/bin", HOME=tmp, AI_COORDINATOR_HOME=str(root), LANG="C.UTF-8",
                   PYTHONPATH=str(old / "src"))
        r = subprocess.run(["/usr/bin/python3.13", "-W", "ignore", "-m", "ai_coordinator.cli", "new", "--project", tmp,
                            "--goal", "migração com leitores"], env=env, capture_output=True, text=True, cwd=tmp)
        tid = json.loads(r.stdout[r.stdout.find("{"):])["id"]
        out["tables_before"] = signature(root)
        q = mp.Queue()
        pre = mp.Process(target=reader, args=(alpha, root, tid, 1.0, q))
        pre.start(); pre.join()
        out["alpha2_reader_on_051_schema"] = q.get()
        readers = [mp.Process(target=reader, args=(alpha, root, tid, 4.0, q)) for _ in range(4)]
        for p in readers:
            p.start()
        time.sleep(1.0)
        env["PYTHONPATH"] = str(alpha / "src")
        t0 = time.perf_counter()
        m = subprocess.run(["/usr/bin/python3.13", "-W", "ignore", "-m", "ai_coordinator.cli", "resume", "--task", tid],
                           env=env, capture_output=True, text=True, cwd=tmp)
        out["migration"] = dict(rc=m.returncode, ms=round((time.perf_counter() - t0) * 1000), tables_after=signature(root))
        for p in readers:
            p.join()
        res = [q.get() for _ in readers]
        out["readers_during_migration"] = dict(ok=sum(r["ok"] for r in res), errors=sum(r["errors"] for r in res),
                                               kinds=sorted({k for r in res for k in r["kinds"]}))
        sys.path.insert(0, str(HERE))
        from prototypes import schema_guard as g
        g.stamp(root, 2)
        try:
            g.enforce(root, 3)
            out["guard_reader_newer_binary"] = "allowed"
        except g.SchemaRefused as err:
            out["guard_reader_newer_binary"] = str(err)
        con = sqlite3.connect((root / "coordination.sqlite").as_uri() + "?mode=ro", uri=True)
        out["integrity"] = con.execute("PRAGMA integrity_check").fetchone()[0]
        con.close()
    return out


if __name__ == "__main__":
    mp.set_start_method("fork")
    print(json.dumps(execute(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()), indent=2, ensure_ascii=False))
