"""M20 - query versus reconciliation, read-only storage and writer contention (alpha.2).

Usage: python3 -m experiments.query_lab <alpha2-root> [python]   (JSON to stdout)
"""
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]


def content_digest(db):
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    h = hashlib.sha256()
    for (name,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
        h.update(name.encode())
        for row in con.execute(f'SELECT * FROM "{name}" ORDER BY rowid'):
            h.update(repr(tuple(row)).encode())
    con.close()
    return h.hexdigest()


def tree(root):
    return sorted(str(p.relative_to(root)) for p in Path(root).rglob("*")
                  if p.is_file() and not p.name.endswith(("-wal", "-shm")))


class Lab:
    def __init__(self, src, python, home):
        self.src, self.python, self.home = src, python, home
        self.env = dict(os.environ, PYTHONPATH=f"{src}{os.pathsep}{LAB}", AI_COORDINATOR_HOME=str(home),
                        PYTHONDONTWRITEBYTECODE="1")

    def py(self, code, *args, wrap=None, timeout=60):
        cmd = [self.python, "-c", code, *map(str, args)]
        if wrap:
            cmd = wrap + cmd
        t = time.monotonic()
        r = subprocess.run(cmd, env=self.env, capture_output=True, text=True, timeout=timeout)
        return r, round((time.monotonic() - t) * 1000, 1)

    def cli(self, *args):
        t = time.monotonic()
        r = subprocess.run([self.python, "-m", "ai_coordinator", *args], env=self.env, capture_output=True,
                           text=True, timeout=60)
        return r, round((time.monotonic() - t) * 1000, 1)


API_RESUME = ("import json,sys\nfrom ai_coordinator.api import Coordinator\n"
              "with Coordinator(sys.argv[1]) as c: print(json.dumps(c.resume(sys.argv[2]),ensure_ascii=False,sort_keys=True))")
RO_QUERY = "import sys\nfrom prototypes.readonly_query import task_get\nimport json\nprint(json.dumps(task_get(sys.argv[1],sys.argv[2]),ensure_ascii=False,sort_keys=True))"


def main(alpha, python):
    src = Path(alpha) / "src"
    out = {"python": python}
    with tempfile.TemporaryDirectory(prefix="mod-query-") as tmp:
        home = Path(tmp) / "data"
        lab = Lab(src, python, home)
        db = home / "coordination.sqlite"
        (Path(tmp) / "proj").mkdir()
        r, _ = lab.py("import json,sys\nfrom ai_coordinator.api import Coordinator\n"
                      "with Coordinator(sys.argv[1]) as c:\n t=c.new_task(sys.argv[2],'query lab')\n"
                      " c.checkpoint(t['id'],t['revision'],{'summary':'s1'})\n"
                      " rid,_,_=c.store.reserve(t['id'],'code','abandoned fixture',max_calls=1)\n"
                      " print(json.dumps({'task':t['id'],'run':rid}))", home, Path(tmp) / "proj")
        ids = json.loads(r.stdout)
        task = ids["task"]
        base_digest, base_tree = content_digest(db), tree(home)

        # A. queries: API resume x3 and read-only prototype x3 must not change content or files.
        api_outputs, ro_outputs, api_ms, ro_ms = [], [], [], []
        for _ in range(3):
            r, ms = lab.py(API_RESUME, home, task); api_outputs.append(r.stdout); api_ms.append(ms)
            r, ms = lab.py(RO_QUERY, home, task); ro_outputs.append(r.stdout); ro_ms.append(ms)
        out["queries"] = {
            "api_content_unchanged": content_digest(db) == base_digest,
            "files_unchanged": tree(home) == base_tree,
            "api_outputs_identical": len(set(api_outputs)) == 1,
            "readonly_equals_api": ro_outputs[0] == api_outputs[0] and len(set(ro_outputs)) == 1,
            "run_status_seen": json.loads(api_outputs[0])["recent_runs"][0]["status"],
            "api_ms": api_ms, "readonly_ms": ro_ms,
        }

        # B. writer contention: another process holds a write transaction for 3 s.
        holder = subprocess.Popen([python, "-c",
            "import sqlite3,sys,time\nc=sqlite3.connect(sys.argv[1],isolation_level=None)\n"
            "c.execute('BEGIN IMMEDIATE');c.execute(\"UPDATE tasks SET updated=updated\")\n"
            "print('locked',flush=True);time.sleep(3);c.execute('COMMIT')", str(db)],
            stdout=subprocess.PIPE, text=True)
        holder.stdout.readline()
        r1, api_lock_ms = lab.py(API_RESUME, home, task)
        r2, ro_lock_ms = lab.py(RO_QUERY, home, task)
        holder.wait()
        out["writer_contention"] = {"hold_seconds": 3, "api_exit": r1.returncode, "api_ms": api_lock_ms,
                                    "readonly_exit": r2.returncode, "readonly_ms": ro_lock_ms,
                                    "api_error": r1.stderr.strip().splitlines()[-1:] }

        # C. read-only storage (bind mount remounted ro inside a user namespace).
        wrap = ["unshare", "-rm", "sh", "-c",
                f'mount --bind "{home}" "{home}" && mount -o remount,bind,ro "{home}" && exec "$@"', "ro"]
        ctl, _ = lab.py("import sys,pathlib\npathlib.Path(sys.argv[1],'probe').write_text('x')", home, wrap=wrap)
        r1, _ = lab.py(API_RESUME, home, task, wrap=wrap)
        r2, _ = lab.py(RO_QUERY, home, task, wrap=wrap)
        out["readonly_storage"] = {"control_write_exit": ctl.returncode,
                                   "control_error": ctl.stderr.strip().splitlines()[-1:],
                                   "wal_files_present": sorted(p.name for p in home.glob("*-wal")) + sorted(p.name for p in home.glob("*-shm")),
                                   "api_output_equals_writable": r1.stdout == api_outputs[0],
                                   "api_exit": r1.returncode, "api_error": r1.stderr.strip().splitlines()[-1:],
                                   "readonly_exit": r2.returncode,
                                   "readonly_equals_writable_api": r2.stdout == api_outputs[0]}

        # D. reconciliation: CLI resume on the abandoned reservation, then again (idempotence).
        pre = content_digest(db)
        c1, c1_ms = lab.cli("resume", "--task", task)
        mid = content_digest(db)
        c2, _ = lab.cli("resume", "--task", task)
        post = content_digest(db)
        r, _ = lab.py(RO_QUERY, home, task)
        after = json.loads(r.stdout)
        out["reconciliation"] = {
            "cli_exit": [c1.returncode, c2.returncode], "cli_ms": c1_ms,
            "first_changed_content": pre != mid, "second_changed_content": mid != post,
            "run_status_after": after["recent_runs"][0]["status"],
            "cli_top_level": sorted(json.loads(c1.stdout)) if c1.returncode == 0 else c1.stderr[-300:],
        }
        r, _ = lab.py(API_RESUME, home, task)
        out["reconciliation"]["api_after_equals_readonly"] = json.loads(r.stdout) == after
    return out


if __name__ == "__main__":
    json.dump(main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "python3.13"), sys.stdout, indent=1)
