"""M11 · Real structural SQLite migration 0.5.1 -> 0.6.1 -> 0.7.0a2 with backup,
interruption (SIGKILL), downgrade after migration and restore. Disposable copies only."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import signal
import sqlite3
import subprocess
import sys
import time
from tempfile import TemporaryDirectory

from experiments.common import environment, run

KILL_DELAYS_MS = (0, 2, 5, 10, 20, 35, 50, 75, *range(100, 162, 3), 200, 300)


def snapshot(path):
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        objects = db.execute(
            "SELECT type,name,sql FROM sqlite_schema WHERE sql IS NOT NULL "
            "AND name NOT LIKE 'sqlite_%' ORDER BY type,name").fetchall()
        integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
        tables = [n for k, n, _ in objects if k == "table"]
        columns = {t: [r[1] for r in db.execute(f"PRAGMA table_info('{t}')")] for t in tables}
        return dict(user_version=db.execute("PRAGMA user_version").fetchone()[0],
                    integrity=integrity, tables=len(tables),
                    signature=sha256(json.dumps(objects, separators=(",", ":")).encode()).hexdigest(),
                    columns=columns)


def backup(source, target):
    with sqlite3.connect(source) as src, sqlite3.connect(target) as dst:
        src.backup(dst)
    return sha256(target.read_bytes()).hexdigest()


def cli(src, root, *args, ok=True):
    env = dict(environment(root), PYTHONPATH=str(src / "src"))
    return run([sys.executable, "-W", "ignore", "-m", "ai_coordinator.cli", *args], env, root, ok=ok)


def killed_open(src, root, task, delay_ms):
    env = dict(environment(root), PYTHONPATH=str(src / "src"))
    proc = subprocess.Popen([sys.executable, "-W", "ignore", "-m", "ai_coordinator.cli", "resume",
                             "--task", task], env=env, cwd=root, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)
    time.sleep(delay_ms / 1000)
    finished_before_kill = proc.poll() is not None
    if not finished_before_kill:
        proc.send_signal(signal.SIGKILL)
    proc.wait()
    return finished_before_kill


def execute(old, mid, new):
    out = dict(versions=dict(old="0.5.1", mid="0.6.1", new="0.7.0a2"), trials=[], interruptions=[])
    with TemporaryDirectory(prefix="modularitas-migration-") as scratch:
        scratch = Path(scratch)
        for rep in range(6):
            root = scratch / f"r{rep}"
            root.mkdir()
            db = root / "state" / "coordination.sqlite"
            task = json.loads(cli(old, root, "new", "--project", root, "--goal", f"migração {rep} ação").stdout)
            payload = root / "cp.json"
            payload.write_text(json.dumps({"summary": "antes da migração ç"}))
            cli(old, root, "checkpoint", "--task", task["id"], "--revision", task["revision"], "--file", payload)
            s0 = snapshot(db)
            bk = root / "backup-pre-0.6.1.sqlite"
            bk_hash = backup(db, bk)
            up = json.loads(cli(mid, root, "resume", "--task", task["id"]).stdout)
            s1 = snapshot(db)
            up2 = json.loads(cli(new, root, "resume", "--task", task["id"]).stdout)
            s2 = snapshot(db)
            # Downgrade after structural migration: old binary on migrated DB.
            down = cli(old, root, "resume", "--task", task["id"], ok=False)
            payload.write_text(json.dumps({"summary": "escrito pela 0.5.1 após migração"}))
            down_cp = cli(old, root, "checkpoint", "--task", task["id"], "--revision",
                          json.loads(down.stdout)["task"]["revision"] if down.returncode == 0 else 0,
                          "--file", payload, ok=False)
            s_down = snapshot(db)
            reopened = json.loads(cli(new, root, "resume", "--task", task["id"]).stdout)
            # Restore: old binary on restored backup; writes after backup are lost (RPO).
            restored = root / "restored"
            (restored / "state").mkdir(parents=True)
            shutil.copyfile(bk, restored / "state" / "coordination.sqlite")
            for extra in ("routes.json", "COORDINATOR.md"):
                if (root / "state" / extra).exists():
                    shutil.copyfile(root / "state" / extra, restored / "state" / extra)
            s_restored = snapshot(restored / "state" / "coordination.sqlite")
            r_task = json.loads(cli(old, restored, "resume", "--task", task["id"]).stdout)
            added_tables = s1["tables"] - s0["tables"]
            added_cols = {t: sorted(set(c) - set(s0["columns"].get(t, [])))
                          for t, c in s1["columns"].items() if set(c) - set(s0["columns"].get(t, []))}
            out["trials"].append(dict(
                rep=rep, user_versions=[s0["user_version"], s1["user_version"], s2["user_version"]],
                tables=[s0["tables"], s1["tables"], s2["tables"]], added_tables=added_tables,
                added_columns=added_cols, signature_changed_by_mid=s0["signature"] != s1["signature"],
                signature_changed_by_new=s1["signature"] != s2["signature"],
                revision_chain=[task["revision"], up["task"]["revision"], up2["task"]["revision"]],
                summary_preserved=up2["task"]["snapshot"]["summary"] == "antes da migração ç",
                downgrade_resume_exit=down.returncode, downgrade_checkpoint_exit=down_cp.returncode,
                downgrade_schema_kept_new=s_down["signature"] == s2["signature"],
                reopened_by_new_revision=reopened["task"]["revision"],
                reopened_summary=reopened["task"]["snapshot"]["summary"],
                backup_sha256=bk_hash, restored_signature_equals_pre=s_restored["signature"] == s0["signature"],
                restored_revision=r_task["task"]["revision"],
                integrity=[s0["integrity"], s1["integrity"], s2["integrity"], s_down["integrity"]]))
        # Interruption during first open of a pre-migration DB by 0.6.1.
        seed = scratch / "seed"
        seed.mkdir()
        task = json.loads(cli(old, seed, "new", "--project", seed, "--goal", "interrupção").stdout)
        reference_root = scratch / "reference"
        shutil.copytree(seed, reference_root)
        cli(mid, reference_root, "resume", "--task", task["id"])
        reference = snapshot(reference_root / "state" / "coordination.sqlite")
        for delay in KILL_DELAYS_MS:
            root = scratch / f"k{delay}"
            shutil.copytree(seed, root)
            finished = killed_open(mid, root, task["id"], delay)
            db = root / "state" / "coordination.sqlite"
            after_kill = snapshot(db)
            state = ("old" if after_kill["signature"] == snapshot(seed / "state" / "coordination.sqlite")["signature"]
                     else "migrated" if after_kill["signature"] == reference["signature"] else "partial")
            rerun = cli(mid, root, "resume", "--task", task["id"], ok=False)
            final = snapshot(db)
            out["interruptions"].append(dict(
                delay_ms=delay, finished_before_kill=finished, state_after_kill=state,
                integrity_after_kill=after_kill["integrity"], tables_after_kill=after_kill["tables"],
                rerun_exit=rerun.returncode, final_matches_reference=final["signature"] == reference["signature"],
                final_integrity=final["integrity"],
                leftover_journal=sorted(p.name for p in (root / "state").glob("coordination.sqlite-*"))))
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("old", "mid", "new"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(json.dumps(execute(args.old.resolve(), args.mid.resolve(), args.new.resolve()), indent=2,
                     ensure_ascii=False))
