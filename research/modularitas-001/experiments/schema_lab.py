"""Measure real SQLite schema differences and a bounded downgrade workflow."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory

from experiments.common import environment, run


def snapshot(path):
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        result = dict(user_version=db.execute("PRAGMA user_version").fetchone()[0],
                      sqlite_schema_cookie=db.execute("PRAGMA schema_version").fetchone()[0],
                      journal=db.execute("PRAGMA journal_mode").fetchone()[0])
        objects = db.execute(
            "SELECT type,name,tbl_name,sql FROM sqlite_schema WHERE sql IS NOT NULL "
            "AND name NOT LIKE 'sqlite_%' ORDER BY type,name"
        ).fetchall()
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        result["signature"] = sha256(json.dumps(objects,separators=(",",":")).encode()).hexdigest()
        return result,{name:(kind,sql) for kind,name,_,sql in objects}


def schema_control(root):
    first, second = root / "one.sqlite", root / "two.sqlite"
    for path in (first,second):
        with sqlite3.connect(path) as db:
            db.execute("CREATE TABLE metadata(name TEXT PRIMARY KEY)")
            if path == second:
                db.execute("CREATE TABLE extra_fixture(value INTEGER)")
    old, _ = snapshot(first)
    new, _ = snapshot(second)
    assert old["user_version"] == new["user_version"] and old["signature"] != new["signature"]
    return dict(same_user_version=True, same_signature=False,
                user_version=old["user_version"])


def run_cases(stable, alpha):
    trials = []
    with TemporaryDirectory(prefix="modularitas-schema-") as scratch:
        for i in range(6):
            root = Path(scratch) / str(i)
            root.mkdir()
            base_env = environment(root)
            stable_env = dict(base_env,PYTHONPATH=str(stable/"src"))
            alpha_env = dict(base_env,PYTHONPATH=str(alpha/"src"))
            database = root/"state"/"coordination.sqlite"
            cli = [sys.executable,"-m","ai_coordinator.cli"]
            task = json.loads(run([*cli,"new","--project",root,"--goal","tarefa estável compatível"],
                                  stable_env,root).stdout)
            initial, baseline = snapshot(database)
            up = json.loads(run([*cli,"resume","--task",task["id"]],alpha_env,root).stdout)
            upgraded, after = snapshot(database)
            assert up["task"]["id"] == task["id"] and up["task"]["revision"] == task["revision"]
            back = json.loads(run([*cli,"resume","--task",task["id"]],stable_env,root).stdout)
            assert back["task"]["id"] == task["id"] and back["task"]["revision"] == task["revision"]
            payload = root/"checkpoint.json"
            payload.write_text(json.dumps({"summary":"checkpoint posterior"}))
            updated = json.loads(run([*cli,"checkpoint","--task",task["id"],"--revision",task["revision"],
                                      "--file",payload],stable_env,root).stdout)
            readback = json.loads(run([*cli,"resume","--task",task["id"]],alpha_env,root).stdout)
            assert updated["revision"] == task["revision"] + 1
            assert readback["task"]["snapshot"]["summary"] == "checkpoint posterior"
            final, post_rollback = snapshot(database)
            trials.append(dict(rep=i,initial=initial,upgraded=upgraded,after_rollback=final,
                               added=sorted(set(after)-set(baseline)),removed=sorted(set(baseline)-set(after)),
                               changed=sorted(k for k in set(after)&set(baseline) if after[k]!=baseline[k]),
                               rollback_restores_schema=post_rollback==baseline,task_revision_preserved=True))
        control = schema_control(Path(scratch))
    return dict(stable="0.6.1",alpha="0.7.0a2",trials=trials,synthetic_control=control)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stable",type=Path)
    parser.add_argument("alpha",type=Path)
    args = parser.parse_args()
    print(json.dumps(run_cases(args.stable.resolve(),args.alpha.resolve()),indent=2))
