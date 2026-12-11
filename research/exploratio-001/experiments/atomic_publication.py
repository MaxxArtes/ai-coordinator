"""Test durable claim publication after abrupt exits of an owned subprocess."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from time import perf_counter_ns


SCENARIOS=("intent","between","committed_lost_ack","normal")
ARMS=("split","atomic")
DIGEST=sha256(b"synthetic-result").hexdigest()
DDL="""
CREATE TABLE request (id TEXT PRIMARY KEY);
CREATE TABLE evidence (id TEXT PRIMARY KEY REFERENCES request(id), digest TEXT NOT NULL);
CREATE TABLE claims (id TEXT PRIMARY KEY REFERENCES evidence(id), digest TEXT NOT NULL);
"""


def connect(path):
    db=sqlite3.connect(path,timeout=4)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=FULL")
    db.execute("PRAGMA foreign_keys=ON")
    return db


def abrupt(stage,fault):
    if fault==stage:
        os._exit(41)


def publish(path,arm,fault,operation):
    with connect(path) as db:
        db.execute("INSERT OR IGNORE INTO request VALUES (?)",(operation,))
        db.commit()
        abrupt("intent",fault)
        if arm=="atomic":
            db.execute("BEGIN IMMEDIATE")
        db.execute("INSERT OR IGNORE INTO evidence VALUES (?,?)",(operation,DIGEST))
        if arm=="split":
            db.commit()
        abrupt("between",fault)
        db.execute("INSERT OR IGNORE INTO claims VALUES (?,?)",(operation,DIGEST))
        db.commit()
        abrupt("committed_lost_ack",fault)
    print("ack",flush=True)


def inspect(path):
    with sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True) as db:
        proof,claim,valid=db.execute("""
            SELECT (SELECT COUNT(*) FROM evidence), (SELECT COUNT(*) FROM claims),
                   (SELECT COUNT(*) FROM evidence JOIN claims USING(id)
                                                 WHERE evidence.digest=claims.digest AND
                                                       claims.digest=?)
        """,(DIGEST,)).fetchone()
    return proof,claim,valid


def run():
    rows=[]
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        for seed in range(12):
            for arm in ARMS:
                for fault in SCENARIOS:
                    path=root/f"{seed}-{arm}-{fault}.sqlite"
                    with sqlite3.connect(path) as db:
                        db.executescript(DDL)
                    prefix=[sys.executable,"-m","experiments.atomic_publication","--worker",
                            str(path),arm]
                    tick=perf_counter_ns()
                    first=subprocess.run(prefix+[fault,"op"],capture_output=True,timeout=7)
                    proof,claim,replay=inspect(path)
                    assert first.returncode==(0 if fault=="normal" else 41)
                    assert b"ack" in first.stdout if fault=="normal" else not first.stdout
                    assert claim==replay
                    launches=1
                    if not replay:
                        retry=subprocess.run(prefix+["normal","op"],capture_output=True,timeout=7)
                        assert retry.returncode==0
                        launches+=1
                    assert inspect(path)==(1,1,1)
                    rows.append(dict(seed=seed,arm=arm,fault=fault,proof=proof,claim=claim,
                                     reusable_before_retry=bool(replay),launches=launches,
                                     elapsed_ns=perf_counter_ns()-tick))
    return rows


if __name__=="__main__":
    if len(sys.argv)>1:
        publish(Path(sys.argv[2]),sys.argv[3],sys.argv[4],sys.argv[5])
    else:
        print(json.dumps(run(),separators=(",",":")))
