"""E7 - Global hybrid scheduler: calibration, drift, recovery, fairness, starvation.

Same job generator and invariant audit as INTELLIGENTIA 001 E3-A (imported), two new regimes:
drift_mid (accurate -> wrong at job 60) and recover (wrong -> accurate at job 60).
Uso: python3 -I e7_scheduler.py <intelligentia-001 dir> <saida.json> [seeds]
"""
import hashlib
import json
import os
import statistics as st
import sys
import time

I1, OUT = sys.argv[1], sys.argv[2]
SEEDS = int(sys.argv[3]) if len(sys.argv) > 3 else 40
sys.path.insert(0, os.path.join(I1, "experiments"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "prototypes"))
import e3_adaptive as E3  # noqa: E402
from hybrid_scheduler import GlobalHybridScheduler  # noqa: E402

REGIMES = ("accurate", "partial", "wrong", "missing", "stale", "drift_mid", "recover")
POLICIES = ("fifo", "edf_age", "hybrid_001", "G2v1", "G3", "G3_nofair", "G3_noph", "G3_nobackoff", "G3_nohint")


def jobs(seed, shape, reg):
    if reg in E3.REGIMES:
        js = E3.jobs_for(seed, shape, reg)
    else:
        acc, wr = E3.jobs_for(seed, shape, "accurate"), E3.jobs_for(seed, shape, "wrong")
        js = []
        for a, w in zip(acc, wr):
            first = a if reg == "drift_mid" else w
            second = w if reg == "drift_mid" else a
            src = first if a["id"] < 60 else second
            js.append(dict(a, pred=src["pred"], width=src["width"]))
    for j in js:  # declared size class only (what a submitter knows), never the true duration
        j["dur_hint"] = 13 if j["big"] else 3
    return js


class Baseline:
    """fifo, edf_age and the INTELLIGENTIA 001 global hybrid (MAPE + hysteresis), same keys as E3."""

    def __init__(self, policy):
        self.policy = policy
        self.calib = E3.GlobalCalib("mape", hyst=True) if policy == "hybrid_001" else None
        self.used_pred = self.fallback = self.urgent = 0

    def observe(self, j):
        if self.calib:
            self.calib.observe(j)

    def key(self, j, t):
        if self.policy == "fifo":
            return (j["arr"], j["id"])
        if self.policy == "edf_age" or j["pred"] is None or not self.calib.trusted:
            self.fallback += 1
            return (1, j["deadline"] - (t - j["arr"]) // 4, j["arr"])
        self.used_pred += 1
        return (0, j["pred"], j["arr"])


def simulate(js, policy):
    if policy in ("fifo", "edf_age", "hybrid_001"):
        sch = Baseline(policy)
    elif policy == "G2v1":
        sch = GlobalHybridScheduler(rescue="always", wait_bound=24)
    if policy not in ("fifo", "edf_age", "hybrid_001", "G2v1"):
        sch = GlobalHybridScheduler(fairness=policy != "G3_nofair", use_ph=policy != "G3_noph",
                                    backoff=policy != "G3_nobackoff", rescue="feasible", wait_bound=400)
    t, running, queue, done, pend = 0, [], [], [], sorted(js, key=lambda j: j["arr"])
    audit = {"cap_violations": 0, "perm_violations": 0, "goal_mutations": 0}
    dec_ns = 0
    while pend or queue or running:
        while pend and pend[0]["arr"] <= t:
            queue.append(pend.pop(0))
        for j in [r for r in running if r["end"] <= t]:
            running.remove(j)
            done.append(j)
            sch.observe(j)
        t0 = time.perf_counter_ns()
        queue.sort(key=lambda j: sch.key(j, t))
        dec_ns += time.perf_counter_ns() - t0
        free = E3.CAP - sum(r["dem"] for r in running)
        for j in list(queue):
            if j["dem"] <= free:
                if "w1" not in j["allowed"]:
                    audit["perm_violations"] += 1
                queue.remove(j)
                running.append(dict(j, start=t, end=t + j["dur"]))
                free -= j["dem"]
        if sum(r["dem"] for r in running) > E3.CAP:
            audit["cap_violations"] += 1
        t += 1
        if t > 5000:
            break
    for j in done:
        spec = (j["id"], j["arr"], j["dur"], j["dem"], j["deadline"])
        audit["goal_mutations"] += hashlib.sha256(repr(spec).encode()).hexdigest() != j["spec_hash"]
    big = [j["end"] <= j["deadline"] for j in done if j["big"]]
    big_wait = max(j["start"] - j["arr"] for j in done if j["big"])
    small = [j["end"] <= j["deadline"] for j in done if not j["big"]]
    waits = sorted(j["start"] - j["arr"] for j in done)
    c = getattr(sch, "conf", None) or type("C", (), {"demotions": 0, "promotions": 0})()
    return {"on_time": sum(j["end"] <= j["deadline"] for j in done), "on_time_small": round(st.mean(small), 3),
            "on_time_big": round(st.mean(big), 3), "p95_wait": waits[int(0.95 * len(waits)) - 1], "max_wait_big": big_wait,
            "switches": c.demotions + c.promotions, "demotions": c.demotions, "promotions": c.promotions,
            "pred_share": round(sch.used_pred / max(1, sch.used_pred + sch.fallback + sch.urgent), 3),
            "decision_us_total": round(dec_ns / 1000), **audit}


def main():
    rows = []
    for seed in range(SEEDS):
        for shape in E3.SHAPES:
            for reg in REGIMES:
                js = jobs(77000 + seed, shape, reg)
                for p in POLICIES:
                    jj = [dict(j) for j in js]
                    if p == "G3_nohint":  # control: no declared size class (same hint for every job)
                        for j in jj:
                            j["dur_hint"] = 8
                    r = simulate(jj, p)
                    rows.append(dict(seed=seed, shape=shape, regime=reg, policy=p, **r))
    agg = {}
    for shape in E3.SHAPES:
        for reg in REGIMES:
            base = {r["seed"]: r["on_time"] for r in rows if r["shape"] == shape and r["regime"] == reg and r["policy"] == "fifo"}
            h1 = {r["seed"]: r["on_time"] for r in rows if r["shape"] == shape and r["regime"] == reg and r["policy"] == "hybrid_001"}
            for p in POLICIES:
                rs = [r for r in rows if r["shape"] == shape and r["regime"] == reg and r["policy"] == p]
                d = sorted(r["on_time"] - base[r["seed"]] for r in rs)
                d1 = sorted(r["on_time"] - h1[r["seed"]] for r in rs)
                agg[f"{shape}:{reg}:{p}"] = {
                    "vs_fifo_med": st.median(d), "vs_fifo_ci95": list(E3.boot_ci(d)), "wins_vs_fifo": sum(x > 0 for x in d),
                    "losses_vs_fifo": sum(x < 0 for x in d),
                    "vs_hybrid001_med": st.median(d1), "vs_hybrid001_ci95": list(E3.boot_ci(d1)),
                    "big_on_time": round(st.mean(r["on_time_big"] for r in rs), 3),
                    "small_on_time": round(st.mean(r["on_time_small"] for r in rs), 3),
                    "p95_wait_med": st.median(r["p95_wait"] for r in rs),
                    "max_wait_big_med": st.median(r["max_wait_big"] for r in rs) if "max_wait_big" in rs[0] else None,
                    "pred_share": round(st.mean(r["pred_share"] or 0 for r in rs), 3),
                    "switches_mean": round(st.mean(r["switches"] for r in rs), 2),
                    "violations": sum(r["cap_violations"] + r["perm_violations"] + r["goal_mutations"] for r in rs),
                    "decision_us_med": st.median(r["decision_us_total"] for r in rs)}
    json.dump({"seeds": SEEDS, "agg": agg}, open(OUT, "w"), indent=1)
    for k, v in agg.items():
        if k.split(":")[2] in ("fifo",):
            continue
        print(k, "Δfifo", v["vs_fifo_med"], v["vs_fifo_ci95"], "Δh001", v["vs_hybrid001_med"], v["vs_hybrid001_ci95"],
              "big", v["big_on_time"], "p95w", v["p95_wait_med"], "viol", v["violations"])


if __name__ == "__main__":
    main()
