"""Evaluate a fixed conservative index rule on held-out seeds."""
import json
from statistics import median
from experiments.run import SCENARIOS, evaluate


def run():
    rows = []
    for scale in (48, 120):
        for scenario in SCENARIOS:
            for seed in range(44200, 44232):
                for policy in ("selective", "holdout"):
                    rows.append(dict(scale=scale, scenario=scenario, seed=seed, policy=policy,
                                     **evaluate(seed, scale, scenario, 4, "proof", policy)))
    summary = []
    for scale in (48, 120):
        for scenario in SCENARIOS:
            g = {(r["seed"], r["policy"]):r for r in rows
                 if r["scale"] == scale and r["scenario"] == scenario}
            summary.append(dict(scale=scale, scenario=scenario,
                                work_reduction=median(1-g[s,"holdout"]["work"]/g[s,"selective"]["work"]
                                                      for s in range(44200, 44232)),
                                minimum_correct=min(g[s,"holdout"]["correct"] for s in range(44200, 44232)),
                                virtual_delta=median(g[s,"holdout"]["elapsed_virtual"] -
                                                     g[s,"selective"]["elapsed_virtual"]
                                                     for s in range(44200, 44232))))
    return {"rows": rows, "summary": summary}


if __name__ == "__main__":
    print(json.dumps(run(),separators=(",", ":")))
