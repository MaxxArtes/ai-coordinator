"""Same seeded hook protocol, with official Rust and Go toolchains if supplied."""
from argparse import ArgumentParser
import json
import os
from pathlib import Path
from random import Random
from statistics import mean,median
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic

from benchmark_hooks import ROOT,generate,p95,run


def main():
    parser=ArgumentParser()
    parser.add_argument("--rustc",required=True,type=Path)
    parser.add_argument("--go",required=True,type=Path)
    opts=parser.parse_args()
    raw=[]
    with TemporaryDirectory() as tmp:
        folder=Path(tmp)
        go,rust=folder/"go-probe",folder/"rust-probe"
        environments=dict(os.environ,GOTOOLCHAIN="local",GOENV="off",GOPROXY="off",
                          CGO_ENABLED="0",GOMAXPROCS="3",GOCACHE=str(folder/"gocache"))
        specs={
            "go":([str(opts.go.resolve()),"build","-trimpath","-ldflags=-s -w","-o",str(go),
                   str(ROOT/"experiments/hook.go")],go,environments,[str(opts.go.resolve()),"version"]),
            "rust":([str(opts.rustc.resolve()),"-O","-C","strip=symbols",
                     str(ROOT/"experiments/hook.rs"),"-o",str(rust)],rust,None,
                    [str(opts.rustc.resolve()),"--version"]),
        }
        controls=["py_cold_native","py_persistent_native","py_batched_native"]
        arms=controls+[f"{lang}_{m}" for lang in specs for m in ("cold","persistent","batched")]
        builds={}
        for key,(args,path,env,version) in specs.items():
            t=monotonic()
            subprocess.run(args,env=env,check=True,timeout=90)
            builds[key]={"compile_s":monotonic()-t,"binary_b":path.stat().st_size,
                         "version":subprocess.check_output(version,text=True).strip()}
        for seed in range(9250,9257):
            for size in (32,2048):
                order=arms[:]
                Random(seed+size).shuffle(order)
                items=generate(seed,size,24)
                for mode in order:
                    lang=mode.split("_")[0]
                    compiled=lang in specs
                    target=specs[lang][1] if compiled else None
                    raw.append({"seed":seed,"size":size,**run(target,mode,items,compiled)})
    summary={}
    for size in (32,2048):
        for arm in arms:
            group=[r for r in raw if r["size"]==size and r["mode"]==arm]
            delays=[v for row in group for v in row["latency_ms"]]
            summary[f"{size}/{arm}"]={
                "mean_ms":mean(delays),"p95_ms":p95(delays),"median_wall_ms":median(x["wall_ms"] for x in group),
                "median_worker_cpu_ms":median(x["worker_cpu_ms"] for x in group),
                "median_ready_ms":median(ready) if (ready:=[x["ready_ms"] for x in group if x["ready_ms"] is not None]) else None,
                "median_ready_rss_kib":median(rss) if (rss:=[x["ready_rss_kib"] for x in group if x["ready_rss_kib"]]) else None}
    (ROOT/"benchmarks/compiled_hooks.json").write_text(json.dumps(
        {"builds":builds,"summary":summary,"raw":raw},indent=2)+"\n")
    print(f"{len(raw)} trials, {sum(x['request_count'] for x in raw)} verified answers")


if __name__=="__main__":
    main()
