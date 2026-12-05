"""Measure local observer pipeline. Reads only owned PIDs and public OS counters."""
from collections import defaultdict
import json
from math import ceil
import os
from pathlib import Path
import socket
import sqlite3
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic,sleep,thread_time

ROOT=Path(__file__).resolve().parents[1]
MODES=("every_full_sync","cached_full_batch","sentinel_full_batch")


def read_sample(owned,detail):
    samples=[]
    for ident in owned:
        try:
            tail=Path(f"/proc/{ident}/stat").read_text().rsplit(")",1)[1].split()
            samples.append((ident,int(tail[19]),int(tail[11])+int(tail[12]),int(tail[21])))
        except (OSError,IndexError,ValueError):
            samples.append((ident,None,None,None))
    memory=None
    if detail:
        try:
            info=Path("/proc/meminfo").read_text().splitlines()
            memory=next(int(line.split()[1])*1024 for line in info if line.startswith("MemAvailable:"))
        except (OSError,StopIteration,IndexError,ValueError):
            pass
    return {"processes":samples,"mem_available":memory,"detail":detail}


def trial(mode, n, seconds):
    owned=[os.getpid()]
    children=[]
    try:
        for _ in range(n-1):
            children.append(subprocess.Popen([sys.executable,"-c","import time; time.sleep(20)"],
                            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL))
        owned.extend(child.pid for child in children)
        return collect(mode,owned,seconds)
    finally:
        for child in children:
            child.terminate()
            child.wait(timeout=2)


def collect(mode,owned,seconds):
    phase=defaultdict(float)
    view_ages=[]
    emitted=0
    full=0
    tx=0
    wire_bytes=0
    next_rich=0.
    cached=None
    last_view_time=None
    last_sample=None
    pending=[]
    left,right=socket.socketpair()
    with TemporaryDirectory() as folder, left, right:
        left.settimeout(.3)
        right.settimeout(.3)
        sqlite=sqlite3.connect(Path(folder)/"observations.sqlite")
        with sqlite:
            sqlite.execute("CREATE TABLE samples (seq INTEGER PRIMARY KEY, body TEXT)")
        def flush():
            nonlocal tx
            if not pending:
                return
            start=thread_time()
            with sqlite:
                sqlite.executemany("INSERT INTO samples VALUES (?,?)",pending)
            phase["persist"]+=thread_time()-start
            tx+=1
            pending.clear()

        wall=monotonic()
        for i in range(ceil(seconds/.10)):
            sleep(max(0,wall+i*.10-monotonic()))
            now=monotonic()
            capture_full=mode=="every_full_sync" or now>=next_rich
            if capture_full or mode=="sentinel_full_batch":
                start=thread_time()
                data=read_sample(owned if capture_full else owned[:1],capture_full)
                data["timestamp"]=now
                phase["collect"]+=thread_time()-start
                if capture_full:
                    full+=1
                    next_rich=now+.52
                start=thread_time()
                packed=json.dumps(data,separators=(",",":")).encode()
                phase["encode"]+=thread_time()-start
                start=thread_time()
                # One small local datagram-equivalent frame. Receive exact size on the stream.
                left.sendall(packed)
                raw=bytearray()
                while len(raw)<len(packed):
                    chunk=right.recv(len(packed)-len(raw))
                    if not chunk:
                        raise RuntimeError("short IPC frame")
                    raw.extend(chunk)
                phase["ipc"]+=thread_time()-start
                wire_bytes+=len(raw)
                start=thread_time()
                last_sample=json.loads(raw)
                if capture_full:
                    cached=last_sample
                    last_view_time=last_sample["timestamp"]
                phase["aggregate"]+=thread_time()-start
                pending.append((emitted,raw.decode()))
                emitted+=1
                if mode=="every_full_sync" or len(pending)>=5:
                    flush()
            start=thread_time()
            assert cached is not None and last_sample is not None
            age=(now-last_view_time)*1000
            view=json.dumps({"age_ms":age,"resident_scope_count":len(cached["processes"]),
                             "focus":last_sample["processes"][0],"mem":cached["mem_available"]})
            phase["view"]+=thread_time()-start
            assert view
            view_ages.append(age)
        flush()
        sqlite.close()
    observed=monotonic()-wall
    return dict(mode=mode,target_pids=len(owned),samples=emitted,full_samples=full,
                transactions=tx,wire_bytes=wire_bytes,
                p95_rich_view_age_ms=sorted(view_ages)[ceil(.95*len(view_ages))-1],
                phase_ms={name:1000*value for name,value in phase.items()},
                observer_cpu_pct_one_core=100*sum(phase.values())/observed,elapsed_s=observed)


def main():
    data=[]
    for rep in range(3):
        for n in (1,8):
            for mode in MODES[rep:]+MODES[:rep]:
                data.append(dict(repetition=rep,**trial(mode,n,2.2)))
    stats={}
    for n in (1,8):
        for mode in MODES:
            a=[r for r in data if r["mode"]==mode and r["target_pids"]==n]
            stats[f"{n}/{mode}"]={key:median(r[key] for r in a) for key in (
                "wire_bytes","transactions","p95_rich_view_age_ms","observer_cpu_pct_one_core")}
    (ROOT/"benchmarks/telemetry_transport.json").write_text(json.dumps(
        {"summary":stats,"raw":data},indent=2)+"\n")
    print(json.dumps(stats))


if __name__=="__main__":
    main()
