"""E1: FIFO, EDF+aging 0.5 (DISTRIBUTIO 001), EDF+guard 250 (DISTRIBUTIO 002) and GOV with ablations."""
import json, os, statistics, sys
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sched as S

ARMS = [("fifo", "fifo", None), ("edf_a05", "edf_a05", None), ("edf_cap", "edf_cap", None), ("gov", "gov", None)] + \
       [(f"gov-{c}", "gov", tuple(x for x in S.COMPONENTS if x != c)) for c in S.COMPONENTS] + \
       [("gov_none", "gov", ())]
SEEDS = range(32)


def job(a):
    s, sc, (name, pol, comps), pred = a
    r = S.run(s, sc, pol, pred, comps); r["arm"] = name; return r


if __name__ == "__main__":
    jobs = [(s, sc, arm, pr) for s in SEEDS for sc in S.SCEN for arm in ARMS for pr in ("good", "bad")]
    with Pool(4) as p:
        rows = p.map(job, jobs, chunksize=16)
    out = sys.argv[1]
    json.dump(rows, open(os.path.join(out, "e1_rows.json"), "w"))
    ks = ["miss", "big_miss", "wait_p50", "wait_p99", "max_wait", "big_wait_p95", "starved", "throughput",
          "makespan", "jain", "cpu_over", "budget_over", "done"]
    lines = ["scen,pred,arm," + ",".join(ks)]
    for sc in S.SCEN:
        for pr in ("good", "bad"):
            for name, _, _ in ARMS:
                sub = [x for x in rows if x["scen"] == sc and x["arm"] == name and x["pred"] == pr]
                lines.append(f"{sc},{pr},{name}," + ",".join(str(round(statistics.median(x[k] for x in sub), 3)) for k in ks))
    open(os.path.join(out, "e1_summary.csv"), "w").write("\n".join(lines) + "\n")
    print(len(rows), "runs")
