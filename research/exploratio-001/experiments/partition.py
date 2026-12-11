"""Holdout physical scaling for one index vs replicated or sharded builders."""
from concurrent.futures import ProcessPoolExecutor
import json
import resource
from statistics import median
import subprocess
import sys
from time import perf_counter_ns

from experiments.autonomy_runner import fixture, parallel, run_index


def sharded(values, queries):
    data=[[] for _ in range(4)]
    keys=[[] for _ in range(4)]
    for row in values:
        data[row[0]%4].append(row)
    for key in queries:
        keys[key%4].append(key)
    result={}
    with ProcessPoolExecutor(max_workers=4) as pool:
        work=[pool.submit(run_index, rows, lookups) for rows,lookups in zip(data,keys)]
        for future in work:
            result.update(future.result())
    return result


def experiment(seed,size,strategy):
    values,query=fixture(seed,size,"varied")
    lookup=list(dict.fromkeys(query))
    expected=[0]*96
    for key,value in values:
        expected[key]+=value
    start=perf_counter_ns()
    cpu_before=usage()
    if strategy=="single":
        result=run_index(values,lookup)
    elif strategy=="replicate":
        result=parallel(values,lookup,run_index)
    else:
        result=sharded(values,lookup)
    cpu_end=usage()
    elapsed=perf_counter_ns()-start
    assert [result[k] for k in query]==[expected[k] for k in query]
    return {"seed":seed,"size":size,"strategy":strategy,"elapsed_ns":elapsed,
            "cpu_seconds":cpu_end[0]-cpu_before[0],"self_peak_kib":cpu_end[1],
            "child_peak_kib":cpu_end[2] or None,"correct":len(query)}


def usage():
    parent,child=(resource.getrusage(who) for who in (resource.RUSAGE_SELF,resource.RUSAGE_CHILDREN))
    return (parent.ru_utime+parent.ru_stime+child.ru_utime+child.ru_stime,
            parent.ru_maxrss,child.ru_maxrss)


def run():
    arms=("single","replicate","partition")
    sizes=(24_000,120_000,480_000)
    rows=[]
    for size in sizes:
        for seed in range(44700,44704):
            for arm in (arms if seed%2==0 else arms[::-1]):
                rows.append(json.loads(subprocess.check_output(
                    [sys.executable,"-m","experiments.partition",str(seed),str(size),arm],
                    timeout=25)))
    summary=[]
    for size in sizes:
        for arm in arms:
            group=[r for r in rows if (r["size"],r["strategy"])==(size,arm)]
            summary.append(dict(size=size,strategy=arm,**{
                k:median(r[k] for r in group) for k in ("elapsed_ns","cpu_seconds","self_peak_kib")}))
    return {"rows":rows,"summary":summary}


if __name__=="__main__":
    if len(sys.argv)==4:
        print(json.dumps(experiment(int(sys.argv[1]),int(sys.argv[2]),sys.argv[3])))
    else:
        print(json.dumps(run(),separators=(",",":")))
