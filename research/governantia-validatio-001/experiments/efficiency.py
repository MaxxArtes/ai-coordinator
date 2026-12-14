"""SQLite telemetry test with terminal events committed individually."""
from hashlib import sha256
import json
import math
from pathlib import Path
import resource
import sqlite3
from statistics import median
import subprocess
import sys
import tempfile
import time


def percentile(items,fraction):
    return sorted(items)[math.ceil(len(items)*fraction)-1]


def sqlite_worker(events,batch):
    started=time.perf_counter_ns()
    cpu=time.process_time_ns()
    with tempfile.TemporaryDirectory() as tmp:
        db=sqlite3.connect(Path(tmp)/"events.sqlite")
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=FULL")
        db.executescript("CREATE TABLE telemetry(id INTEGER PRIMARY KEY,data TEXT);"
                         "CREATE TABLE terminal(id INTEGER PRIMARY KEY,state TEXT);")
        ages=[]
        commits=terminal=0
        payload="synthetic-telemetry"*5
        for offset in range(0,events,batch):
            rows=[]
            for i in range(offset,min(offset+batch,events)):
                rows.append((i,payload,time.perf_counter_ns()))
            db.executemany("INSERT INTO telemetry VALUES (?,?)",((i,v) for i,v,_ in rows))
            db.commit()
            commits+=1
            now=time.perf_counter_ns()
            ages.extend(now-t for _,_,t in rows)
            for i,_,_ in rows:
                if i%64==0:
                    db.execute("INSERT INTO terminal VALUES (?,?)",(i,"final"))
                    db.commit()
                    terminal+=1
        assert db.execute("PRAGMA integrity_check").fetchone()==("ok",)
        assert db.execute("SELECT COUNT(*) FROM telemetry").fetchone()==(events,)
        assert db.execute("SELECT COUNT(*) FROM terminal").fetchone()==(terminal,)
        db.close()
    return dict(events=events,batch=batch,elapsed_ns=time.perf_counter_ns()-started,
                cpu_ns=time.process_time_ns()-cpu,rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                p50_ns=percentile(ages,.50),p95_ns=percentile(ages,.95),
                p99_ns=percentile(ages,.99),telemetry_commits=commits,terminal_commits=terminal)


def sqlite_run():
    rows=[]
    for n in (256,2048,8192):
        for repeat in range(4):
            for batch in ((1,8,32) if repeat%2==0 else (32,8,1)):
                outcome=subprocess.check_output([sys.executable,"-m","experiments.efficiency",
                                                 str(n),str(batch)],timeout=45)
                rows.append(dict(repeat=repeat,**json.loads(outcome)))
    return rows


def bytes_run():
    stats=[]
    for seed in range(46300,46332):
        for n in (8,64,256):
            full=[]
            refs=[]
            backing={}
            for i in range(n):
                record=dict(operation=f"{seed}-{i}",scope="lab-read",snapshot=f"version-{i//4}",
                            completion="verified",proof=f"synthetic-audit-{seed}-{i}"*10,
                            result={"rows":list(range(32)),"text":"synthetic" * 24})
                blob=json.dumps(record,separators=(",",":"),sort_keys=True).encode()
                digest=sha256(blob).hexdigest()
                backing[digest]=(i,blob)
                full.append(blob)
                refs.append(json.dumps({"id":digest,"state":"verified"},separators=(",",":")).encode())
            recovered=0
            for digest,(i,blob) in backing.items():
                if i%8!=0:
                    continue
                assert sha256(blob).hexdigest()==digest and json.loads(blob)["scope"]=="lab-read"
                recovered+=len(blob)
            stats.append(dict(seed=seed,events=n,full_bytes=sum(map(len,full)),
                              reference_bytes=sum(map(len,refs)),retrieved_bytes=recovered,
                              provider_tokens=None))
    return stats


if __name__=="__main__":
    if len(sys.argv)==3:
        print(json.dumps(sqlite_worker(int(sys.argv[1]),int(sys.argv[2]))))
    else:
        print(json.dumps(sqlite_run()))
