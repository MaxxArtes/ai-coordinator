"""Physical SQLite traffic with bounded flush and durable terminal records."""
import json
import math
import os
from pathlib import Path
from queue import Empty, Queue
import resource
import sqlite3
import subprocess
import sys
import tempfile
from threading import Event, Thread
from time import perf_counter_ns, process_time_ns, sleep


def percentile(values,fraction):
    return sorted(values)[math.ceil(len(values)*fraction)-1]


def schema(db):
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=FULL")
    db.execute("PRAGMA wal_autocheckpoint=0")
    db.executescript("CREATE TABLE stream(id INTEGER PRIMARY KEY,payload TEXT);"
                     "CREATE TABLE terminal(id INTEGER PRIMARY KEY);")


def sample(policy,held,rep,*,checkpoint_policy=None,burst_size=32):
    adaptive_checkpoint = policy=="adaptive" if checkpoint_policy is None else checkpoint_policy=="selective"
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"store.sqlite"
        writer=sqlite3.connect(path)
        reader=sqlite3.connect(path)
        schema(writer)
        if held:
            reader.execute("BEGIN")
            assert reader.execute("SELECT COUNT(*) FROM stream").fetchone()==(0,)
        items=Queue()
        start=Event()
        total=1024

        def produce():
            start.wait()
            for i in range(total):
                items.put((i,perf_counter_ns()))
                if i%burst_size==burst_size-1:
                    sleep(.0008)  # Define an identical paced-arrival workload.
            items.put(None)

        thread=Thread(target=produce,daemon=True)
        thread.start()
        ages=[]
        terminal=0
        terminal_ages=[]
        bytes_peak=0
        max_debt=0
        checkpoints=0
        commits=0
        started=perf_counter_ns()
        cpu=process_time_ns()
        start.set()
        done=False
        backlog=[]
        previous_debt=0
        while not done:
            one=items.get()
            if one is None:
                break
            backlog.append(one)
            depth=items.qsize()
            target=1 if policy=="single" else 16 if policy=="fixed" else (
                32 if depth>=24 else 8 if depth>=7 else 1)
            while len(backlog)<target:
                if policy=="adaptive":
                    left=1_500_000-(perf_counter_ns()-backlog[0][1])
                    if left<=0:
                        break
                    wait=left/1e9
                else:
                    wait=.004
                try:
                    item=items.get(timeout=wait)
                except Empty:
                    break
                if item is None:
                    done=True
                    break
                backlog.append(item)
            writer.executemany("INSERT INTO stream VALUES (?,?)",
                               ((i,"synthetic-payload") for i,_ in backlog))
            writer.commit()
            now=perf_counter_ns()
            ages.extend(now-t for _,t in backlog)
            commits+=1
            for i,arrived in backlog:
                if i%64==0:
                    writer.execute("INSERT INTO terminal VALUES (?)",(i,))
                    writer.commit()
                    terminal+=1
                    terminal_ages.append(perf_counter_ns()-arrived)
            backlog.clear()
            wal=Path(str(path)+"-wal").stat().st_size
            bytes_peak=max(bytes_peak,wal)
            due=commits%16==0
            if adaptive_checkpoint:
                due=(commits%16==0 and previous_debt<32) or commits%64==0
            if due:
                _,frames,moved=writer.execute("PRAGMA wal_checkpoint(PASSIVE)").fetchone()
                previous_debt=frames-moved
                max_debt=max(max_debt,previous_debt)
                checkpoints+=1
        thread.join(timeout=2)
        assert not thread.is_alive()
        if held:
            assert reader.execute("SELECT COUNT(*) FROM stream").fetchone()==(0,)
        reader.rollback()
        assert writer.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()==(0,0,0)
        assert writer.execute("SELECT COUNT(*) FROM stream").fetchone()==(total,)
        assert writer.execute("SELECT COUNT(*) FROM terminal").fetchone()==(16,)
        assert writer.execute("PRAGMA integrity_check").fetchone()==("ok",)
        writer.close()
        reader.close()
        return dict(policy=policy,held=held,rep=rep,records=total,terminal=terminal,
                    elapsed_ns=perf_counter_ns()-started,cpu_ns=process_time_ns()-cpu,
                    p50=percentile(ages,.50),p95=percentile(ages,.95),p99=percentile(ages,.99),
                    terminal_p99=percentile(terminal_ages,.99),
                    wal_peak_bytes=bytes_peak,max_frame_debt=max_debt,commits=commits,
                    checkpoints=checkpoints,rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


def child(path,mode):
    db=sqlite3.connect(path)
    schema(db)
    db.execute("INSERT INTO stream VALUES (?,?)",(1,"atomic-test"))
    db.execute("INSERT INTO terminal VALUES (?)",(1,))
    if mode=="committed":
        db.commit()
    os._exit(29)


def recovery():
    rows=[]
    with tempfile.TemporaryDirectory() as tmp:
        for rep in range(8):
            for mode in ("uncommitted","committed"):
                path=Path(tmp)/f"{mode}-{rep}.sqlite"
                start=perf_counter_ns()
                worker=subprocess.run([sys.executable,"-m","experiments.cp3_sqlite",
                                       "--child",str(path),mode],timeout=5)
                assert worker.returncode==29
                with sqlite3.connect(path) as db:
                    count=db.execute("SELECT COUNT(*) FROM stream").fetchone()[0]
                    terminal=db.execute("SELECT COUNT(*) FROM terminal").fetchone()[0]
                    assert db.execute("PRAGMA integrity_check").fetchone()==("ok",)
                assert count==terminal==int(mode=="committed")
                rows.append(dict(rep=rep,mode=mode,records=count,terminal=terminal,
                                 reopen_ns=perf_counter_ns()-start))
    return rows


def run():
    rows=[]
    for rep in range(6):
        modes=("single","fixed","adaptive")
        for held in (False,True):
            for policy in modes if rep%2==0 else modes[::-1]:
                args=[sys.executable,"-m","experiments.cp3_sqlite","--worker",policy,str(int(held)),str(rep)]
                rows.append(json.loads(subprocess.check_output(args,timeout=8)))
    return {"traffic":rows,"interruption":recovery()}


if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="--worker":
        print(json.dumps(sample(sys.argv[2],bool(int(sys.argv[3])),int(sys.argv[4]))))
    elif len(sys.argv)>1 and sys.argv[1]=="--child":
        child(Path(sys.argv[2]),sys.argv[3])
    else:
        print(json.dumps(run(),separators=(",",":")))
