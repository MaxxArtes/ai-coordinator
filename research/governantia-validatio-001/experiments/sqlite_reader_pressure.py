"""SQLite WAL checkpoint behavior with a pinned read snapshot."""
import json
from pathlib import Path
import sqlite3
from statistics import median
import tempfile
from time import perf_counter_ns

from experiments.efficiency import percentile


def run_one(rep,hold_snapshot):
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"fixture.sqlite"
        writer=sqlite3.connect(path,timeout=1)
        reader=sqlite3.connect(path,timeout=1)
        try:
            writer.execute("PRAGMA journal_mode=WAL")
            writer.execute("PRAGMA synchronous=FULL")
            writer.execute("PRAGMA wal_autocheckpoint=0")
            writer.execute("CREATE TABLE samples (id INTEGER PRIMARY KEY, val TEXT)")
            writer.commit()
            if hold_snapshot:
                reader.execute("BEGIN")
                assert reader.execute("SELECT COUNT(*) FROM samples").fetchone()==(0,)
            commits=[]
            wal=[]
            checkpoints=[]
            for batch in range(64):
                begin=perf_counter_ns()
                writer.executemany("INSERT INTO samples VALUES (?,?)",
                                   ((batch*64+i,"synthetic"*10) for i in range(64)))
                writer.commit()
                commits.append(perf_counter_ns()-begin)
                if batch%8==7:
                    checkpoints.append(writer.execute("PRAGMA wal_checkpoint(PASSIVE)").fetchone())
                    wal.append(Path(str(path)+"-wal").stat().st_size)
            if hold_snapshot:
                assert reader.execute("SELECT COUNT(*) FROM samples").fetchone()==(0,)
            reader.rollback()
            truncated=writer.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
            assert truncated==(0,0,0)
            assert writer.execute("PRAGMA integrity_check").fetchone()==("ok",)
            assert writer.execute("SELECT COUNT(*) FROM samples").fetchone()==(4096,)
            return dict(rep=rep,held=hold_snapshot,p95_commit_ns=percentile(commits,.95),
                        p99_commit_ns=percentile(commits,.99),wal_peak_bytes=max(wal),
                        final_attempt=checkpoints[-1],all_checkpoints=checkpoints)
        finally:
            reader.close()
            writer.close()


def run():
    return [run_one(rep,held) for rep in range(6) for held in
            ((False,True) if rep%2==0 else (True,False))]


if __name__=="__main__":
    print(json.dumps(run(),separators=(",",":")))
