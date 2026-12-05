"""Seeded parity and latency for short, synthetic local notification requests."""
import argparse
from importlib.util import find_spec
import json
from math import ceil
from pathlib import Path
import random
import resource
from statistics import mean, median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import zlib

ROOT=Path(__file__).resolve().parents[1]
MODES=("py_cold_native","py_persistent_pure","py_persistent_native","py_batched_native",
       "c_cold","c_persistent","c_batched")


def usage():
    x=resource.getrusage(resource.RUSAGE_CHILDREN)
    return x.ru_utime+x.ru_stime


def generate(seed,size,n):
    r=random.Random(seed)
    alphabet=b"abcdefghijklmnop0123456789"
    out=[]
    for i in range(n):
        quota,age=r.randrange(0,115),r.randrange(0,36)
        data=bytes(r.choice(alphabet) for _ in range(size))
        state="unknown" if quota>100 or age>30 else "warn" if quota<=10 else "ok"
        out.append((f"{i} {quota} {age} ".encode()+data+b"\n",
                    f"{i} {state} {zlib.crc32(data):08x}\n".encode()))
    return out


def status_rss(pid):
    try:
        line=next(x for x in Path(f"/proc/{pid}/status").read_text().splitlines()
                  if x.startswith("VmRSS:"))
        return int(line.split()[1])
    except (OSError,StopIteration):
        return None


def run(exe,mode,items):
    argv=[str(exe)] if mode.startswith("c_") else [sys.executable,"-I",str(ROOT/"experiments/hook.py")]
    if mode.endswith("_pure"):
        argv.append("--pure")
    cpu0=usage()
    whole=perf_counter_ns()
    delays=[]
    rss=None
    startup=None
    if "_cold" in mode:
        for data,expected in items:
            t=perf_counter_ns()
            result=subprocess.run(argv,input=data,capture_output=True,timeout=4,check=True)
            delays.append(perf_counter_ns()-t)
            assert result.stdout==expected,(mode,result.stdout,expected)
    else:
        with subprocess.Popen(argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE) as p:
            t=perf_counter_ns()
            p.stdin.write(b"0 9 0 probe\n")
            p.stdin.flush()
            assert p.stdout.readline()==f"0 warn {zlib.crc32(b'probe'):08x}\n".encode()
            startup=perf_counter_ns()-t
            rss=status_rss(p.pid)
            group=8 if "_batched" in mode else 1
            for i in range(0,len(items),group):
                t=perf_counter_ns()
                segment=items[i:i+group]
                p.stdin.write(b"".join(a for a,_ in segment))
                p.stdin.flush()
                for _,expected in segment:
                    received=p.stdout.readline()
                    delays.append(perf_counter_ns()-t)
                    assert received==expected,(mode,received,expected)
            p.stdin.close()
            assert p.wait(timeout=4)==0
    second=(perf_counter_ns()-whole)/1e9
    return {"mode":mode,"request_count":len(items),"worker_cpu_ms":(usage()-cpu0)*1000,
            "latency_ms":[x/1e6 for x in delays],"ready_ms":None if startup is None else startup/1e6,
            "ready_rss_kib":rss,"wall_ms":second*1000,"throughput_rps":len(items)/second,
            "request_bytes":sum(len(x) for x,_ in items),"response_bytes":sum(len(y) for _,y in items)}


def p95(x):
    return sorted(x)[ceil(.95*len(x))-1]


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",type=Path,default=ROOT/"benchmarks/hooks.json")
    args=parser.parse_args()
    rows=[]
    with TemporaryDirectory() as tmp:
        exe=Path(tmp)/"hook"
        subprocess.run(["cc","-std=c11","-O2","-Wall","-Wextra","-Werror",str(ROOT/"experiments/hook_native.c"),
                        "-o",str(exe)],check=True)
        sizes={"native_binary":exe.stat().st_size,"python_executable":Path(sys.executable).stat().st_size}
        for seed in range(9201,9208):
            for size in (32,2048):
                items=generate(seed,size,30)
                arms=list(MODES)
                random.Random(seed+size).shuffle(arms)
                for mode in arms:
                    rows.append(dict(seed=seed,size=size,**run(exe,mode,items)))
    summary={}
    for size in (32,2048):
        summary[size]={}
        for mode in MODES:
            subset=[r for r in rows if r["size"]==size and r["mode"]==mode]
            pooled=[x for r in subset for x in r["latency_ms"]]
            summary[size][mode]={"mean_ms":mean(pooled),"p95_ms":p95(pooled),
                "median_worker_cpu_ms_per_trial":median(r["worker_cpu_ms"] for r in subset),
                "median_wall_ms":median(r["wall_ms"] for r in subset),
                "median_throughput_rps":median(r["throughput_rps"] for r in subset),
                "median_ready_ms":median(r["ready_ms"] for r in subset) if subset[0]["ready_ms"] else None,
                "median_ready_rss_kib":median(vals) if (vals:=[r["ready_rss_kib"] for r in subset if r["ready_rss_kib"]]) else None}
    args.output.write_text(json.dumps({"sizes_b":sizes,"summary":summary,"raw":rows},indent=2)+"\n")
    print(f"{len(rows)} trials and {sum(r['request_count'] for r in rows)} byte-exact verified replies")


if __name__=="__main__":
    main()
