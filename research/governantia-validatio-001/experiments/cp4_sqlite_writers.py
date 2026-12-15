"""Local WAL contention and an independent progress reader."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import resource
import sqlite3
import subprocess
import sys
import tempfile
from threading import Barrier, Event, Thread
from time import perf_counter_ns, process_time_ns

from experiments.cp3_sqlite import percentile


def sample(count,workers,batch):
    with tempfile.TemporaryDirectory() as temp:
        path=Path(temp)/"store.sqlite"
        with sqlite3.connect(path) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=FULL")
            db.executescript("CREATE TABLE telemetry(id INTEGER PRIMARY KEY);"
                             "CREATE TABLE terminal(id INTEGER PRIMARY KEY);")
        stop=Event()
        wake=Event()
        ready=Barrier(workers+1)
        measures=[]
        prepared=perf_counter_ns()

        def observe():
            with sqlite3.connect(path,timeout=4) as db:
                while not stop.is_set():
                    wake.wait(.005)
                    wake.clear()
                    measures.append(db.execute("SELECT COUNT(*) FROM telemetry").fetchone()[0])
                measures.append(db.execute("SELECT COUNT(*) FROM telemetry").fetchone()[0])

        reader=Thread(target=observe)
        reader.start()

        def execute(worker):
            db=sqlite3.connect(path,timeout=4)
            db.execute("PRAGMA synchronous=FULL")
            db.execute("PRAGMA wal_autocheckpoint=0")
            keys=list(range(worker,count,workers))
            aged=[]
            peaks=[]
            ready.wait(timeout=5)
            try:
                for offset in range(0,len(keys),batch):
                    part=keys[offset:offset+batch]
                    db.executemany("INSERT INTO telemetry VALUES (?)",((key,) for key in part))
                    db.commit()
                    wall=perf_counter_ns()-prepared
                    aged.extend([wall]*len(part))
                    for key in part:
                        if key%64==0:
                            db.execute("INSERT INTO terminal VALUES (?)",(key,))
                            db.commit()
                    if offset%128==0:
                        wake.set()
                        wal=path.with_name(path.name+"-wal")
                        peaks.append(wal.stat().st_size)
                return aged,peaks
            finally:
                db.close()

        started=perf_counter_ns()
        cpu=process_time_ns()
        try:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures=[pool.submit(execute,i) for i in range(workers)]
                ready.wait(timeout=5)
                outcomes=[f.result(timeout=12) for f in futures]
        finally:
            stop.set()
            wake.set()
            reader.join(timeout=5)
        elapsed=perf_counter_ns()-started
        with sqlite3.connect(path) as db:
            assert db.execute("SELECT COUNT(*) FROM telemetry").fetchone()==(count,)
            assert db.execute("SELECT COUNT(*) FROM terminal").fetchone()==(count//64,)
            assert db.execute("PRAGMA integrity_check").fetchone()==("ok",)
        assert measures and measures==sorted(measures) and measures[-1]==count
        ages=[x for group,_ in outcomes for x in group]
        peaks=[x for _,group in outcomes for x in group]
        return dict(count=count,writers=workers,batch=batch,p50=percentile(ages,.5),
                    p95=percentile(ages,.95),p99=percentile(ages,.99),
                    elapsed_ns=elapsed,cpu_ns=process_time_ns()-cpu,
                    logical_failures=0,reads=len(measures),wal_sample_peak=max(peaks),
                    rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


def run():
    rows=[]
    for count in (2048,8192):
        for rep in range(4):
            arms=[(1,1),(1,16),(4,1),(4,16)]
            for w,b in arms if rep%2==0 else arms[::-1]:
                raw=subprocess.check_output(
                    [sys.executable,"-m","experiments.cp4_sqlite_writers",str(count),str(w),str(b)],
                    timeout=25)
                rows.append(dict(rep=rep,**json.loads(raw)))
    return rows


if __name__=="__main__":
    rows=sample(*map(int,sys.argv[1:])) if len(sys.argv)>1 else run()
    print(json.dumps(rows,separators=(",",":")))
