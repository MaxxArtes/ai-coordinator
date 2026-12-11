"""Reproduce the first capacity-borrowing ablation on the pinned WPS-02 simulator."""

import argparse
import hashlib
import json
from pathlib import Path
import runpy
from statistics import median
from tempfile import TemporaryDirectory


SOURCE_SHA256 = "f61bbf95b771ce51a82be3ace550ece3a40bc7497c83f7b0d7c4c37e06510ff3"
ADMISSION = "            if not full and not mission_full:"
BORROWING = """            reserved_slots = sum(not other for other in queues if other is not queue)
            can_borrow = sum(map(len, queues)) < policy.capacity - reserved_slots
            if not full and (not mission_full or can_borrow):"""


def compare(source: Path) -> list[dict]:
    data = source.read_bytes()
    if hashlib.sha256(data).hexdigest() != SOURCE_SHA256:
        raise ValueError("Expected the WPS-02 simulator from CONTINUUM 001 CP-006")

    with TemporaryDirectory(prefix="core-evolution-wps02-") as directory:
        original_path = Path(directory) / "original.py"
        original_path.write_bytes(data)
        original = runpy.run_path(str(original_path))
        variant = Path(directory) / "borrowing.py"
        code = data.decode("utf-8")
        if code.count(ADMISSION) != 1:
            raise ValueError("Unexpected simulator admission condition")
        variant.write_text(code.replace(ADMISSION, BORROWING), encoding="utf-8", newline="\n")
        trial = runpy.run_path(str(variant))

    results = []
    policy = original["POLICIES"]["rr8_mission_retry"]
    for scenario in original["SCENARIOS"]:
        workloads = [original["workload"](seed, scenario) for seed in original["SEEDS"]]
        baseline = [original["evaluate"](workload, policy) for workload in workloads]
        candidate = [trial["evaluate"](workload, policy) for workload in workloads]
        summary = {"scenario": scenario, "pairs": len(workloads)}
        for metric in ("quiet_rate", "rate", "worst_rate"):
            deltas = [100 * (after[metric] - before[metric]) for before, after in zip(baseline, candidate, strict=True)]
            summary[f"{metric}_pp"] = {
                "median": round(median(deltas), 2),
                "min": round(min(deltas), 2),
                "negative_pairs": sum(delta < 0 for delta in deltas),
            }
        summary["p95_completed_ticks"] = [median(row["p95"] for row in group) for group in (baseline, candidate)]
        summary["max_retained"] = max(row["peak_retained"] for row in candidate)
        results.append(summary)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Local copy of CP-006 experiments/approval_fairness.py")
    print(json.dumps(compare(parser.parse_args().source), indent=2))
