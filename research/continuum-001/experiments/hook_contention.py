"""Warm queued-load ablation on identical synthetic arrival timelines."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from itertools import product
import json
import os
from pathlib import Path
from random import Random
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic,sleep

from benchmark_hooks import ROOT,generate,p95


def trial(command, workers, items, interval):
    with ExitStack() as stack:
        children=[stack.enter_context(subprocess.Popen(command,stdin=subprocess.PIPE,
                   stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)) for _ in range(workers)]
        for child in children:
            child.stdin.write(b"0 9 0 probe\n")
            child.stdin.flush()
            assert child.stdout.readline().startswith(b"0 warn")
        start=monotonic()+.012
        def issue(index):
            child=children[index]
            results=[]
            for i in range(index,len(items),workers):
                request,expected=items[i]
                target=start+i*interval
                sleep(max(0,target-monotonic()))
                child.stdin.write(request)
                child.stdin.flush()
                got=child.stdout.readline()
                elapsed=max(0,monotonic()-target)*1e3
                assert got==expected,(index,i,got)
                results.append(elapsed)
            return results
        with ThreadPoolExecutor(workers) as pool:
            latency=[x for values in pool.map(issue,range(workers)) for x in values]
        elapsed=monotonic()-start
        for child in children:
            child.stdin.close()
            assert child.wait(timeout=4)==0
    return {"p95_queue_to_reply_ms":p95(latency),"median_queue_to_reply_ms":median(latency),
            "duration_ms":elapsed*1e3,"rps":len(items)/elapsed,"samples":latency}


def main():
    p=ArgumentParser()
    p.add_argument("--rustc",required=True,type=Path)
    p.add_argument("--go",required=True,type=Path)
    a=p.parse_args()
    rows=[]
    with TemporaryDirectory() as path:
        place=Path(path)
        go,rust=place/"go",place/"rust"
        env=dict(os.environ,GOPROXY="off",GOTOOLCHAIN="local",GOENV="off",GOCACHE=str(place/"cache"),
                 CGO_ENABLED="0",GOMAXPROCS="3")
        subprocess.run([str(a.go.resolve()),"build","-trimpath","-ldflags=-s -w","-o",str(go),
                        str(ROOT/"experiments/hook.go")],env=env,check=True,timeout=75)
        subprocess.run([str(a.rustc.resolve()),"-O","-C","strip=symbols",str(ROOT/"experiments/hook.rs"),
                        "-o",str(rust)],check=True,timeout=75)
        commands={"python":[sys.executable,"-I",str(ROOT/"experiments/hook.py")],
                  "go":[str(go)],"rust":[str(rust)]}
        for seed in range(9300,9306):
            fixture=generate(seed,2048,256)
            variants=list(product(commands,(1,2),(120,400)))
            Random(seed).shuffle(variants)
            for lang,workers,interval in variants:
                rows.append(dict(seed=seed,language=lang,workers=workers,interval_us=interval,
                                 **trial(commands[lang],workers,fixture,interval/1_000_000)))
    summary={}
    for lang,workers,interval in product(commands,(1,2),(120,400)):
        runs=[row for row in rows if (row["language"],row["workers"],row["interval_us"])==
              (lang,workers,interval)]
        assert len(runs)==6
        summary[f"{lang}/{workers}/{interval}"]={
            k:median(r[k] for r in runs) for k in ("p95_queue_to_reply_ms","duration_ms","rps")}
    (ROOT/"benchmarks/hook_contention.json").write_text(json.dumps(
        {"raw":rows,"summary":summary},separators=(",",":"))+"\n")
    print(json.dumps(summary,sort_keys=True))


if __name__=="__main__":
    main()
