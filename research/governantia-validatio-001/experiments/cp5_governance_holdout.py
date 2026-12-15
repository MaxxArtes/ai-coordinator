"""Test priorities on independent workload shapes without changing authorization."""
from collections import defaultdict
import gzip
import json
import random

from experiments.cp3_admission import Job, simulate, verify
from experiments.cp4_paired_audit import compare


SHAPES = ("long_first", "interleaved_bursts", "short_urgent")
REGIMES = ("accurate", "partial", "wrong", "missing")
POLICIES = ("fifo", "predicted", "hybrid", "calibrated", "aging", "protected")


def workload(seed, shape, regime):
    rng = random.Random(seed)
    for index in range(110):
        arrivals = {
            "long_first": index // 4,
            "interleaved_bursts": index // 20 * 10 + index % 3,
            "short_urgent": index // 3,
        }
        big = rng.random() < {"long_first": .88 if index < 22 else .15,
                              "interleaved_bursts": .50, "short_urgent": .38}[shape]
        demand = rng.randint(4, 6) if big else rng.randint(1, 2)
        duration = rng.randint(8, 19) if big else rng.randint(1, 5)
        slack = rng.randint(2, 7) if shape == "short_urgent" and not big else rng.randint(9, 24)
        error = rng.randint(-4, 4)
        bad = rng.randint(1, 3) if big else rng.randint(12, 22)
        prediction = {"accurate": duration, "partial": max(1, duration + error),
                      "wrong": bad, "missing": None}[regime]
        arrival = arrivals[shape]
        expiry = arrival + 6 if index % 23 == 0 else 250
        yield Job(index, arrival, duration, demand, prediction, arrival + duration + slack,
                  index % 19 != 0, expiry)


def run():
    rows = []
    for seed in range(48100, 48132):
        for shape in SHAPES:
            for regime in REGIMES:
                jobs = tuple(workload(seed, shape, regime))
                for policy in POLICIES:
                    row = simulate(seed, regime, policy, jobs=jobs)
                    trace = row.pop("trace")
                    verify(seed, regime, trace, jobs=jobs)
                    row.update(shape=shape, on_time=row.get("on_time", 0),
                               completed=row.get("completed", 0), trace_events=len(trace))
                    rows.append(row)
    return rows


def summarize(rows):
    by_group = defaultdict(list)
    for row in rows:
        by_group[row["shape"], row["regime"]].append(row)
    comparisons = []
    for (shape, regime), group in by_group.items():
        for control, treatment in (("fifo", "aging"), ("aging", "protected")):
            relevant = [row for row in group if row["arm"] in (control, treatment)]
            for metric in ("on_time", "small_rate", "large_rate"):
                evidence = compare(relevant, control, treatment, metric)
                comparisons.append(dict(shape=shape, regime=regime, **evidence))
    return comparisons


if __name__ == "__main__":
    from pathlib import Path
    results = run()
    out = Path("data/cp5")
    out.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(results, separators=(",", ":")).encode()
    (out / "governance_holdout.json.gz").write_bytes(gzip.compress(payload, mtime=0))
    (out / "governance_holdout_effects.json").write_text(json.dumps(summarize(results), indent=2) + "\n")
