"""M26 · (a) read-only queries under sustained concurrent writes: prototype mode=ro reader vs the
Core API reader, N processes, latency, errors, torn reads; (b) fail-closed schema epoch guard
against older binaries and foreign databases, with a no-guard control. Uses the alpha.2 and
0.5.1 checkouts unchanged; all state in a temporary directory."""
import argparse
from hashlib import sha256
import json
import multiprocessing as mp
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parents[1]


def writer(src, root, seconds, out):
    sys.path.insert(0, str(src / "src"))
    from ai_coordinator.api import Coordinator
    c = Coordinator(root)
    tid = c.active_tasks(str(root))[0]["id"]
    n, end = 0, time.time() + seconds
    while time.time() < end:
        rev = c.resume(tid)["task"]["revision"]
        c.checkpoint(tid, rev, {"summary": f"w{rev}"})
        n += 1
    out.put(("writer", n))


def reader(src, root, mode, seconds, out):
    sys.path.insert(0, str(src / "src"))
    sys.path.insert(0, str(HERE))
    from ai_coordinator.api import Coordinator
    from prototypes.readonly_query import open_readonly
    tid = Coordinator(root).active_tasks(str(root))[0]["id"] if mode == "api" else None
    if tid is None:
        s = open_readonly(root)
        tid = s.db.execute("SELECT id FROM tasks LIMIT 1").fetchone()[0]
        s.db.close()
    lat, errors, torn, regress, last = [], [], 0, 0, 0
    end = time.time() + seconds
    while time.time() < end:
        t0 = time.perf_counter()
        try:
            if mode == "readonly":
                s = open_readonly(root)
                task = s.task(tid)
                s.db.close()
            else:
                with Coordinator(root) as c:
                    task = c.resume(tid)["task"]
        except Exception as err:  # noqa: BLE001
            errors.append(type(err).__name__ + ": " + str(err)[:80])
            continue
        lat.append((time.perf_counter() - t0) * 1000)
        rev, summary = task["revision"], task["snapshot"].get("summary", "")
        if rev > 1 and summary != f"w{rev - 1}":
            torn += 1
        if rev < last:
            regress += 1
        last = rev
    out.put(("reader", dict(calls=len(lat), errors=len(errors), error_kinds=sorted(set(errors))[:3],
                            torn=torn, regressions=regress,
                            p50=round(statistics.median(lat), 1) if lat else None,
                            p95=round(sorted(lat)[int(len(lat) * .95) - 1], 1) if lat else None,
                            max=round(max(lat), 1) if lat else None)))


def load(src, scratch, mode, n, seconds=5):
    root = scratch / f"{mode}-{n}"
    root.mkdir()
    sys.path.insert(0, str(src / "src"))
    from ai_coordinator.api import Coordinator
    with Coordinator(root) as c:
        c.new_task(str(root), "concorrência de leitura")
    q = mp.Queue()
    procs = [mp.Process(target=writer, args=(src, root, seconds, q))]
    procs += [mp.Process(target=reader, args=(src, root, mode, seconds, q)) for _ in range(n)]
    for p in procs:
        p.start()
    got = [q.get(timeout=seconds + 60) for _ in procs]
    for p in procs:
        p.join()
    readers = [r for k, r in got if k == "reader"]
    lat95 = [r["p95"] for r in readers if r["p95"] is not None]
    return dict(mode=mode, readers=n, writes=next(r for k, r in got if k == "writer"),
                calls=sum(r["calls"] for r in readers), errors=sum(r["errors"] for r in readers),
                error_kinds=sorted({e for r in readers for e in r["error_kinds"]}),
                torn=sum(r["torn"] for r in readers), regressions=sum(r["regressions"] for r in readers),
                worst_p95=max(lat95) if lat95 else None, worst_max=max(r["max"] or 0 for r in readers))


def tree_hash(root):
    """Logical digest of every row (ignores -shm bookkeeping that a read-only open may touch)."""
    import sqlite3
    con = sqlite3.connect((Path(root) / "coordination.sqlite").resolve().as_uri() + "?mode=ro", uri=True)
    try:
        return sha256("\n".join(con.iterdump()).encode()).hexdigest()
    finally:
        con.close()


def guard_case(name, python, src, root, supported, args, guarded=True):
    env = dict(PATH="/usr/bin:/bin", HOME=str(root / "home"), AI_COORDINATOR_HOME=str(root),
               PYTHONPATH=f"{src / 'src'}:{HERE}", LANG="C.UTF-8")
    before = tree_hash(root)
    cmd = [python, "-W", "ignore", "-m", "prototypes.schema_guard", root, str(supported), "--", *args] if guarded \
        else [python, "-W", "ignore", "-m", "ai_coordinator.cli", *args]
    r = subprocess.run([str(c) for c in cmd], env=env, cwd=root, capture_output=True, text=True, timeout=60)
    return dict(case=name, rc=r.returncode, stderr=r.stderr.strip()[-160:], db_unchanged=before == tree_hash(root))


def guard(alpha, old, scratch):
    sys.path.insert(0, str(HERE))
    from prototypes import schema_guard as g
    root = scratch / "guard"
    root.mkdir()
    (root / "home").mkdir()
    sys.path.insert(0, str(alpha / "src"))
    from ai_coordinator.api import Coordinator
    with Coordinator(root) as c:
        tid = c.new_task(str(root), "guarda de schema")["id"]
    out = dict(initial=g.inspect(root))
    g.stamp(root, 2)
    py = "/usr/bin/python3.13"
    cases = [guard_case("alpha2_guarded_supported_2", py, alpha, root, 2, ["resume", "--task", tid]),
             guard_case("v051_guarded_supported_1", py, old, root, 1, ["resume", "--task", tid]),
             guard_case("v051_guarded_checkpoint", py, old, root, 1,
                        ["checkpoint", "--task", tid, "--revision", "1", "--file", "/dev/null"])]
    out["after_alpha2_open"] = g.inspect(root)
    cases.append(guard_case("v051_without_guard_control", py, old, root, 1, ["resume", "--task", tid], guarded=False))
    out["after_v051_unguarded"] = g.inspect(root)
    foreign = scratch / "foreign"
    foreign.mkdir()
    (foreign / "home").mkdir()
    import sqlite3
    con = sqlite3.connect(foreign / "coordination.sqlite")
    con.execute("PRAGMA application_id=1234")
    con.execute("CREATE TABLE x(a)")
    con.commit()
    con.close()
    cases.append(guard_case("foreign_database", py, alpha, foreign, 9, ["resume", "--task", tid]))
    legacy = scratch / "legacy"
    legacy.mkdir()
    (legacy / "home").mkdir()
    with Coordinator(legacy) as c:
        lt = c.new_task(str(legacy), "legado")["id"]
    cases.append(guard_case("legacy_unstamped_epoch0", py, alpha, legacy, 2, ["resume", "--task", lt]))
    out["cases"] = cases
    return out


def execute(alpha, old, scratch):
    out = dict(python=sys.version.split()[0], loads=[])
    for mode, n in (("readonly", 1), ("readonly", 4), ("readonly", 8), ("api", 4), ("api", 8)):
        out["loads"].append(load(alpha, scratch, mode, n))
    out["schema_guard"] = guard(alpha, old, scratch)
    return out


if __name__ == "__main__":
    mp.set_start_method("fork")
    p = argparse.ArgumentParser()
    p.add_argument("alpha", type=Path)
    p.add_argument("old", type=Path)
    p.add_argument("scratch", type=Path)
    a = p.parse_args()
    print(json.dumps(execute(a.alpha.resolve(), a.old.resolve(), a.scratch.resolve()), indent=2, ensure_ascii=False))
