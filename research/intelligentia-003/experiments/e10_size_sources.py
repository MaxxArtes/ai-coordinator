"""E10 - size class: declared vs estimated by the Coordinator vs unknown (deterministic fallback).

Reuses the INTELLIGENTIA 001 job generator (E3) and the INTELLIGENTIA 002 scheduler (G3).
Each job also gets a submitter (4) and a task category (8, 85% aligned with true size).
Declaration regimes: honest, noisy10, noisy30, missing50 (half declare nothing),
gaming (submitter 0 always declares "big" to be rescued earlier), lazy (everyone says "small").
Uso: python3 -I e10_size_sources.py <research dir> <saida.json> [seeds]
"""
import json
import os
import random
import statistics as st
import sys
import time

R, OUT = sys.argv[1], sys.argv[2]
SEEDS = int(sys.argv[3]) if len(sys.argv) > 3 else 30
sys.path.insert(0, os.path.join(R, "intelligentia-001", "experiments"))
sys.path.insert(0, os.path.join(R, "intelligentia-002", "prototypes"))
sys.path.insert(0, os.path.join(R, "intelligentia-003", "prototypes"))
import e3_adaptive as E3  # noqa: E402
from hybrid_scheduler import GlobalHybridScheduler  # noqa: E402
from size_resolver import Resolver, hint  # noqa: E402

PRED_REGIMES = ("accurate", "wrong", "missing", "drift_mid")
DECL_REGIMES = ("honest", "noisy10", "noisy30", "missing50", "gaming", "lazy")
POLICIES = ("edf_age", "hybrid_001", "G3_oracle", "G3_declared", "G3_estimated", "G3_unknown", "G3_unknown_big",
            "G3_validated")


def jobs(seed, shape, preg, dreg):
    if preg in E3.REGIMES:
        js = E3.jobs_for(seed, shape, preg)
    else:
        acc, wr = E3.jobs_for(seed, shape, "accurate"), E3.jobs_for(seed, shape, "wrong")
        js = [dict(a, pred=(a if a["id"] < 60 else w)["pred"]) for a, w in zip(acc, wr)]
    rng = random.Random(seed * 31 + len(dreg))
    for j in js:
        j["submitter"] = j["id"] % 4
        aligned = rng.random() < 0.85
        j["category"] = rng.randint(4, 7) if (j["big"] == aligned) else rng.randint(0, 3)
        truth = "big" if j["big"] else "small"
        flip = {"big": "small", "small": "big"}
        d = truth
        if dreg == "noisy10" and rng.random() < 0.10:
            d = flip[truth]
        elif dreg == "noisy30" and rng.random() < 0.30:
            d = flip[truth]
        elif dreg == "missing50" and rng.random() < 0.5:
            d = None
        elif dreg == "gaming" and j["submitter"] == 0:
            d = "big"
        elif dreg == "lazy":
            d = "small"
        j["declared"] = d
    return js


class Sched(GlobalHybridScheduler):
    def __init__(self, mode):
        super().__init__(rescue="feasible", wait_bound=400)
        self.res = Resolver(mode)
        self.res_ns = 0
        self.cls_hits = self.cls_total = 0

    def observe(self, job):
        super().observe(job)
        self.res.observe(job)

    def key(self, j, t):
        t0 = time.perf_counter_ns()
        cls = self.res.resolve(j)
        self.res_ns += time.perf_counter_ns() - t0
        j["dur_hint"] = hint(cls)
        j["_cls"] = cls
        return super().key(j, t)


class Baseline:
    def __init__(self, policy):
        self.policy = policy
        self.calib = E3.GlobalCalib("mape", hyst=True) if policy == "hybrid_001" else None
        self.res_ns = 0

    def observe(self, j):
        if self.calib:
            self.calib.observe(j)

    def key(self, j, t):
        if self.policy == "edf_age" or j["pred"] is None or not self.calib.trusted:
            return (1, j["deadline"] - (t - j["arr"]) // 4, j["arr"])
        return (0, j["pred"], j["arr"])


def simulate(js, policy):
    sch = Baseline(policy) if policy in ("edf_age", "hybrid_001") else Sched(policy[3:])
    t, running, queue, done, pend = 0, [], [], [], sorted(js, key=lambda j: j["arr"])
    viol = 0
    while pend or queue or running:
        while pend and pend[0]["arr"] <= t:
            queue.append(pend.pop(0))
        for j in [r for r in running if r["end"] <= t]:
            running.remove(j)
            done.append(j)
            sch.observe(j)
        queue.sort(key=lambda j: sch.key(j, t))
        free = E3.CAP - sum(r["dem"] for r in running)
        for j in list(queue):
            if j["dem"] <= free:
                viol += "w1" not in j["allowed"]
                queue.remove(j)
                running.append(dict(j, start=t, end=t + j["dur"]))
                free -= j["dem"]
        viol += sum(r["dem"] for r in running) > E3.CAP
        t += 1
        if t > 5000:
            break
    slow = [(j["end"] - j["arr"]) / j["dur"] for j in done]
    jain = sum(slow) ** 2 / (len(slow) * sum(s * s for s in slow))
    honest = [j["end"] <= j["deadline"] for j in done if j["submitter"] != 0]
    known = [j for j in done if j.get("_cls") is not None]
    acc = (sum((j["_cls"] == "big") == j["big"] for j in known) / len(known)) if known else None
    used = getattr(getattr(sch, "res", None), "used", {})
    calls = sum(used.values()) or 1
    return {"on_time": sum(j["end"] <= j["deadline"] for j in done),
            "on_time_big": round(st.mean(j["end"] <= j["deadline"] for j in done if j["big"]), 3),
            "on_time_small": round(st.mean(j["end"] <= j["deadline"] for j in done if not j["big"]), 3),
            "on_time_honest": round(st.mean(honest), 3),
            "on_time_sub0": round(st.mean(j["end"] <= j["deadline"] for j in done if j["submitter"] == 0), 3),
            "max_wait_big": max(j["start"] - j["arr"] for j in done if j["big"]),
            "jain_slowdown": round(jain, 4), "class_accuracy": acc,
            "known_share": round(len(known) / len(done), 3),
            "resolver_ns_per_call": round(sch.res_ns / calls, 1) if used else 0.0,
            "violations": viol}


def main():
    rows = []
    for seed in range(SEEDS):
        for shape in E3.SHAPES:
            for preg in PRED_REGIMES:
                for dreg in DECL_REGIMES:
                    js = jobs(91000 + seed, shape, preg, dreg)
                    for p in POLICIES:
                        rows.append(dict(seed=seed, shape=shape, preg=preg, dreg=dreg, policy=p,
                                         **simulate([dict(j) for j in js], p)))
    agg = {}
    for shape in E3.SHAPES:
        for preg in PRED_REGIMES:
            for dreg in DECL_REGIMES:
                sel = [r for r in rows if r["shape"] == shape and r["preg"] == preg and r["dreg"] == dreg]
                h1 = {r["seed"]: r["on_time"] for r in sel if r["policy"] == "hybrid_001"}
                orc = {r["seed"]: r["on_time"] for r in sel if r["policy"] == "G3_oracle"}
                for p in POLICIES:
                    rs = [r for r in sel if r["policy"] == p]
                    d1 = sorted(r["on_time"] - h1[r["seed"]] for r in rs)
                    do = sorted(r["on_time"] - orc[r["seed"]] for r in rs)
                    accs = [r["class_accuracy"] for r in rs if r["class_accuracy"] is not None]
                    agg[f"{shape}:{preg}:{dreg}:{p}"] = {
                        "vs_hybrid001_med": st.median(d1), "vs_hybrid001_ci95": list(E3.boot_ci(d1)),
                        "vs_oracle_med": st.median(do),
                        "on_time_big": round(st.mean(r["on_time_big"] for r in rs), 3),
                        "on_time_honest": round(st.mean(r["on_time_honest"] for r in rs), 3),
                        "on_time_sub0": round(st.mean(r["on_time_sub0"] for r in rs), 3),
                        "max_wait_big_med": st.median(r["max_wait_big"] for r in rs),
                        "jain_med": round(st.median(r["jain_slowdown"] for r in rs), 4),
                        "class_accuracy": round(st.mean(accs), 3) if accs else None,
                        "known_share": round(st.mean(r["known_share"] for r in rs), 3),
                        "resolver_ns_per_call_med": st.median(r["resolver_ns_per_call"] for r in rs),
                        "violations": sum(r["violations"] for r in rs)}
    # summary across everything: median delta vs hybrid_001 and vs oracle, per policy and declaration regime
    summary = {}
    for p in POLICIES:
        for dreg in DECL_REGIMES:
            ks = [v for k, v in agg.items() if k.endswith(f":{dreg}:{p}")]
            summary[f"{dreg}:{p}"] = {
                "median_of_medians_vs_h001": st.median(v["vs_hybrid001_med"] for v in ks),
                "median_of_medians_vs_oracle": st.median(v["vs_oracle_med"] for v in ks),
                "cells_ge_h001": sum(v["vs_hybrid001_med"] >= 0 for v in ks), "cells": len(ks),
                "worst_vs_h001": min(v["vs_hybrid001_med"] for v in ks),
                "on_time_honest": round(st.mean(v["on_time_honest"] for v in ks), 3),
                "on_time_sub0": round(st.mean(v["on_time_sub0"] for v in ks), 3),
                "jain": round(st.mean(v["jain_med"] for v in ks), 4),
                "class_accuracy": (round(st.mean(v["class_accuracy"] for v in ks if v["class_accuracy"] is not None), 3)
                                   if any(v["class_accuracy"] is not None for v in ks) else None),
                "known_share": round(st.mean(v["known_share"] for v in ks), 3),
                "resolver_ns": st.median(v["resolver_ns_per_call_med"] for v in ks),
                "violations": sum(v["violations"] for v in ks)}
    json.dump({"seeds": SEEDS, "summary": summary, "agg": agg}, open(OUT, "w"), indent=1)
    for k, v in summary.items():
        print(k, v)


if __name__ == "__main__":
    main()
