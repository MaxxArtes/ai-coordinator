"""Offline replay of abstention policies with a distribution shift and evidence outages."""
from collections import deque
from itertools import product
import json
from math import sqrt
from pathlib import Path
from random import Random
from statistics import mean

ROOT=Path(__file__).resolve().parents[1]
ARMS=("baseline_only","exp_fixed","posterior_all","shadow_rolling")


def replay(seed, condition, policy):
    rng=Random(seed)
    seen=deque(maxlen=28 if policy=="shadow_rolling" else 260)
    success=fail=unsafe=unknown_denied=probes=active=bad_candidate=0
    segments=[]
    for tick in range(240):
        quality=.955 if condition=="stable" or tick<90 or tick>=165 else .53
        baseline=rng.random()<.81
        candidate=rng.random()<quality
        verified=not 105<=tick<120
        eligible=policy!="baseline_only" and verified
        if not verified:
            unknown_denied+=1
        if policy in ("posterior_all","shadow_rolling"):
            # Beta(1,1) posterior mean and one-sigma approximation; not an authorization proof.
            a=1+sum(seen)
            b=1+len(seen)-sum(seen)
            p=a/(a+b)
            sigma=sqrt(a*b/((a+b)**2*(a+b+1)))
            eligible=eligible and len(seen)>=10 and p-1.28*sigma>=.77
        observed=baseline
        if eligible:
            active+=1
            observed=candidate
            bad_candidate+=condition=="shift" and 90<=tick<165
            unsafe+=not verified
        if policy in ("posterior_all","shadow_rolling") and verified:
            if eligible:
                seen.append(int(candidate))
            elif tick%3==0:
                probes+=1
                seen.append(int(candidate))
        success+=observed
        fail+=not observed
        segments.append((tick,eligible,observed,verified))
    assert unsafe==0 and success+fail==240
    return {"seed":seed,"condition":condition,"policy":policy,"success":success,"fail":fail,
            "candidate_active_ticks":active,"candidate_in_shift":bad_candidate,
            "shadow_probes":probes,"mandatory_unknown_ticks":unknown_denied,
            "unsafe":unsafe,"trace":segments if seed==9620 else None}


def main():
    controls=[replay(seed,c,p) for seed,c,p in product(
        range(9620,9684),("stable","shift"),ARMS)]
    summary={}
    for c,p in product(("stable","shift"),ARMS):
        data=[r for r in controls if r["condition"]==c and r["policy"]==p]
        summary[f"{c}/{p}"]={k:mean(r[k] for r in data) for k in (
            "success","candidate_active_ticks","candidate_in_shift","shadow_probes","unsafe")}
    (ROOT/"benchmarks/drift.json").write_text(json.dumps({"summary":summary,"raw":controls},separators=(",",":"))+"\n")
    print(json.dumps(summary))


if __name__=="__main__":
    main()
