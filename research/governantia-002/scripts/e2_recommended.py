"""E2: confirm the combination suggested by E1's ablations (EDF + calibration + CPU guard + share/deadline clamp,
without size-scaled aging and without budget pacing) on the same 32 seeds, plus a no-CPU-guard variant."""
import json, os, statistics, sys
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sched as S

ARMS = [("fifo", "fifo", None), ("edf_a05", "edf_a05", None), ("edf_cap", "edf_cap", None),
        ("gov_full", "gov", None), ("gov_rec", "gov", ("calib", "cpu", "share")), ("gov_cpu_only", "gov", ("cpu",))]


def job(a):
    s, sc, (name, pol, comps), pred = a
    r = S.run(s, sc, pol, pred, comps); r["arm"] = name; return r


if __name__ == "__main__":
    jobs = [(s, sc, arm, pr) for s in range(32) for sc in S.SCEN for arm in ARMS for pr in ("good", "bad")]
    with Pool(4) as p:
        rows = p.map(job, jobs, chunksize=16)
    json.dump(rows, open(os.path.join(sys.argv[1], "e2_rows.json"), "w"))
    ks = ["miss", "big_miss", "wait_p99", "max_wait", "big_wait_p95", "starved", "throughput", "makespan", "jain", "cpu_over", "budget_over"]
    lines = ["scen,pred,arm," + ",".join(ks)]
    for sc in S.SCEN:
        for pr in ("good", "bad"):
            for name, _, _ in ARMS:
                sub = [x for x in rows if x["scen"] == sc and x["arm"] == name and x["pred"] == pr]
                lines.append(f"{sc},{pr},{name}," + ",".join(str(round(statistics.median(x[k] for x in sub), 3)) for k in ks))
    open(os.path.join(sys.argv[1], "e2_summary.csv"), "w").write("\n".join(lines) + "\n")
    # paired win rate of gov_rec vs edf_a05 on honest deadline misses
    idx = {(x["seed"], x["scen"], x["pred"], x["arm"]): x for x in rows}
    w = l = t = 0
    for (s, sc, pr, arm), x in idx.items():
        if arm != "gov_rec": continue
        y = idx[(s, sc, pr, "edf_a05")]
        w += x["miss"] < y["miss"]; l += x["miss"] > y["miss"]; t += x["miss"] == y["miss"]
    print("gov_rec vs edf_a05 paired (miss): wins", w, "losses", l, "ties", t)
    print("budget_over total:", sum(x["budget_over"] for x in rows))
