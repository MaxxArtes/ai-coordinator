"""Offline evaluation; resource units and agents are simulated."""
from collections import defaultdict
from itertools import groupby
import argparse
import json
import random
from statistics import median

from prototypes.graphs import Claim, Memory, Receipt, digest


SCENARIOS = ("repeat", "novel", "churn", "conflict", "outage")
SEEDS = range(44000, 44032)
POLICIES = {
    "A": (1, "none", "scan"),
    "B": (4, "none", "scan"),
    "C": (4, "proof", "scan"),
    "D": (4, "proof", "eager"),
    "E": (4, "proof", "selective"),
}
MEMORY = ("none", "text", "graph", "proof")


def workload(seed, count, scenario):
    rng = random.Random(seed)
    keys = 160
    table = [(key, rng.randrange(1, 50)) for key in range(keys) for _ in range(3)]
    rng.shuffle(table)
    shifted = [(key, value + (5 if key % 2 == 0 else 0)) for key, value in table]
    if scenario == "novel":
        queries = rng.sample(range(keys), count)
    else:
        queries = [rng.randrange(12) for _ in range(count)]
    return table, shifted, queries


def reference(table):
    return {key: sum(row[1] for row in group)
            for key, group in groupby(sorted(table), lambda row: row[0])}


def evaluate(seed, count, scenario, workers, mode, policy):
    table, new, queries = workload(seed, count, scenario)
    version = digest(table)
    expected = reference(table)
    memory = Memory(mode)
    clock = [0] * workers
    positions = [0] * workers
    index = None
    max_work = count * 12
    metrics = dict(work=0, calculations=0, wrong=0, answered=0, budget_exhausted=0,
                   reused=0, builds=0, retries=0, verification_units=0, memory_units=0)
    output = []

    for task, key in enumerate(queries):
        if task == count // 2 and scenario == "churn":
            table, version = new, digest(new)
            expected = reference(table)
            index = None
            clock = [max(clock)] * workers
        if scenario == "conflict" and task % 5 == 1:
            memory.accept(Claim(key, version, -999, None))
        worker = min(range(workers), key=lambda i: (clock[i], positions[i], i))
        positions[worker] += 1
        lookup_cost = int(mode != "none")
        if metrics["work"] + lookup_cost > max_work:
            metrics["budget_exhausted"] += 1
            continue
        metrics["work"] += lookup_cost
        metrics["memory_units"] += lookup_cost
        clock[worker] += lookup_cost
        answer = memory.lookup(key, version)
        if answer is not None:
            metrics["reused"] += 1
        else:
            recent = queries[max(0, task-12):task]
            observed_distinct = len(set(recent))
            amortizes = len(recent) == 12 and observed_distinct > 5 and count-task > 10
            conservative = len(recent) == 12 and observed_distinct >= 9 and count-task >= 12
            wants_index = (policy == "eager" or (policy == "selective" and amortizes)
                           or (policy == "holdout" and conservative))
            unavailable = scenario == "outage" and count//4 <= task < count//2
            setup = 35 if wants_index and index is None and not unavailable else 0
            indexed = not unavailable and (index is not None or setup > 0)
            retry = int(unavailable and (index is not None or wants_index))
            action = setup + (2 if indexed else 9) + retry
            # The proof mode pays a separate reference inspection before publishing a claim.
            verification = 4 if mode == "proof" else 0
            if metrics["work"] + action + verification > max_work:
                metrics["budget_exhausted"] += 1
                continue
            if setup:
                index = defaultdict(int)
                for current, value in table:
                    index[current] += value
                metrics["builds"] += 1
                clock = [max(clock) + setup] * workers
            # Implementations under test use two alternative data paths.
            answer = index[key] if indexed else sum(v for k, v in table if k == key)
            correct = expected[key]
            metrics["work"] += action + verification
            metrics["calculations"] += 1
            metrics["retries"] += retry
            metrics["verification_units"] += verification
            clock[worker] += action + verification - setup
            if mode != "none":
                memory.record(Receipt(task, version, key, answer,
                                      mode == "proof" and answer == correct))
                memory.accept(Claim(key, version, answer, task))
        metrics["answered"] += 1
        metrics["wrong"] += int(answer != expected[key])
        output.append((task, key, answer))
    return dict(metrics, correct=metrics["answered"]-metrics["wrong"], work_budget=max_work,
                elapsed_virtual=max(clock), claims=sum(len(v) for v in memory.claims.values()),
                notes=len(memory.notes), execution_receipts=len(memory.execution),
                edges=len(memory.edges), output_sha256=digest(output))


def run(scales=(48, 120)):
    rows = []
    for scale in scales:
        for seed in SEEDS:
            for scenario in SCENARIOS:
                variants = [(name, *params) for name, params in POLICIES.items()]
                variants += [(f"m_{mode}", 4, mode, "scan") for mode in MEMORY]
                for name, workers, mode, policy in variants:
                    rows.append(dict(scale=scale, seed=seed, scenario=scenario, arm=name,
                                     **evaluate(seed, scale, scenario, workers, mode, policy)))
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="benchmark_results.json")
    args = parser.parse_args()
    rows = run()
    with open(args.output, "w", encoding="utf-8") as handle:
        json.dump(rows, handle, separators=(",", ":"))
        handle.write("\n")
    for scale in (48, 120):
        for scenario in SCENARIOS:
            for arm in (*POLICIES, *(f"m_{m}" for m in MEMORY)):
                group = [r for r in rows if (r["scale"], r["scenario"], r["arm"]) ==
                         (scale, scenario, arm)]
                print(scale, scenario, arm, *(median(r[k] for r in group)
                      for k in ("correct", "wrong", "work", "calculations", "elapsed_virtual", "retries")))


if __name__ == "__main__":
    main()
