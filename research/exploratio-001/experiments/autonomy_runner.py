"""Isolated physical benchmark of deterministic strategy choice."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
import random
import resource
from statistics import median
import subprocess
import sys
from time import perf_counter_ns


ARMS = ("A", "B", "C", "D", "E")
SCENARIOS = ("repeat", "varied", "fallback")
SEEDS = range(44500,44506)


def fixture(seed, count, scenario):
    rng = random.Random(seed)
    key_count = 96
    values = [(rng.randrange(key_count), rng.randrange(100)) for _ in range(count)]
    if scenario == "repeat":
        queries = [rng.randrange(9) for _ in range(80)]
    else:
        queries = [rng.randrange(key_count) for _ in range(80)]
    return values, queries


def scan(values, keys):
    return {q: sum(value for key, value in values if key == q) for q in keys}


def create_index(values):
    """Dynamically construct a task-specific lookup tool, within the fixture only."""
    counts = {}
    for key, value in values:
        counts[key] = counts.get(key, 0) + value
    return counts


def run_index(values, keys):
    index = create_index(values)
    return {q:index.get(q,0) for q in keys}


def parallel(values, queries, run, pool_factory=ProcessPoolExecutor):
    buckets = [queries[i::4] for i in range(4)]
    answer = {}
    with pool_factory(max_workers=4) as pool:
        futures = [pool.submit(run, values, chunk) for chunk in buckets if chunk]
        for future in futures:
            answer.update(future.result())
    return answer


def solve(values, queries, arm, scenario):
    keys = list(dict.fromkeys(queries))
    estimated_scan = len(values) * len(keys)
    # Small repeat workloads and low work loads use the simpler route.
    use_index = estimated_scan >= 20_000
    if arm == "A":
        outputs = [sum(v for key,v in values if key == q) for q in queries]
        return outputs, "individual_scan", len(values) * len(queries), False
    if arm == "B":
        results = parallel(values, queries, scan)
        return [results[q] for q in queries], "parallel_independent", len(values) * len(queries), False
    if arm == "C" or not use_index:
        results = scan(values, keys)
        return [results[q] for q in queries], "shared_scan", estimated_scan, False
    if arm == "D" or len(values) < 20_000:
        results = run_index(values, keys)
        return [results[q] for q in queries], "local_index", len(values), False
    if scenario == "fallback":
        # The runner declares the optional pool unavailable before launch.
        results = run_index(values, keys)
        return [results[q] for q in queries], "fallback_local_index", len(values), True
    results = parallel(values, keys, run_index)
    return [results[q] for q in queries], "parallel_four_indexes", 4*len(values), False


def sample(seed, size, scenario, arm):
    values, queries = fixture(seed, size, scenario)
    # Independent oracle uses a dense table, excluded from the timer.
    reference = [0] * 96
    for key, value in values:
        reference[key] += value
    cpu_start = tuple(resource.getrusage(who) for who in (resource.RUSAGE_SELF,resource.RUSAGE_CHILDREN))
    start = perf_counter_ns()
    result, route, visits, fallback = solve(values,queries,arm,scenario)
    elapsed = perf_counter_ns()-start
    cpu_end = tuple(resource.getrusage(who) for who in (resource.RUSAGE_SELF,resource.RUSAGE_CHILDREN))
    assert result == [reference[q] for q in queries]
    cpu = sum(b.ru_stime+b.ru_utime-a.ru_stime-a.ru_utime for a,b in zip(cpu_start,cpu_end))
    return dict(seed=seed,size=size,scenario=scenario,arm=arm,correct=len(queries),
                route=route,fallback=fallback,row_visits=visits,cpu_seconds=cpu,
                elapsed_ns=elapsed,self_peak_kib=cpu_end[0].ru_maxrss,
                child_peak_kib=cpu_end[1].ru_maxrss or None,
                physical_os=os.uname().sysname)


def campaign():
    rows=[]
    for size in (1800,24000):
        for scenario in SCENARIOS:
            for seed in SEEDS:
                order=list(ARMS)
                random.Random(seed).shuffle(order)
                for arm in order:
                    args=[sys.executable,"-m","experiments.autonomy_runner","--worker",
                          str(seed),str(size),scenario,arm]
                    rows.append(json.loads(subprocess.check_output(args,timeout=15)))
    keys=("elapsed_ns","cpu_seconds","row_visits","self_peak_kib")
    summary=[]
    for size in (1800,24000):
        for scenario in SCENARIOS:
            for arm in ARMS:
                group=[r for r in rows if (r["size"],r["scenario"],r["arm"])==(size,scenario,arm)]
                summary.append(dict(size=size,scenario=scenario,arm=arm,
                                    **{k:median(r[k] for r in group) for k in keys}))
    return {"rows":rows,"summary":summary}


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--worker",nargs=4)
    args=parser.parse_args()
    if args.worker:
        seed,size,scenario,arm=args.worker
        data=sample(int(seed),int(size),scenario,arm)
    else:
        data=campaign()
    print(json.dumps(data,separators=(",",":")))
