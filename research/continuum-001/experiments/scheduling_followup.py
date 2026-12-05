"""Separate-seed follow-up after observing aggressive EDF miss deadlines."""
import json
from statistics import mean

from resident_sched import ROOT,fixture,simulate,verify


def main():
    rows=[]
    for seed in range(9526,9542):
        tasks=fixture(seed,"late_urgent")
        for policy in ("warm_ttl","warm_deadline","protected_aging","feasible_edf"):
            value=simulate(tasks,policy)
            verify(tasks,value)
            rows.append(dict(seed=seed,policy=policy,**value))
    result={}
    for policy in {row["policy"] for row in rows}:
        values=[r for r in rows if r["policy"]==policy]
        result[policy]={k:mean(row[k] for row in values) for k in ("makespan","late","max_wait")}
    (ROOT/"benchmarks/scheduling_followup.json").write_text(
        json.dumps({"summary":result,"raw":rows},sort_keys=True,separators=(",",":"))+"\n")
    print(json.dumps(result,sort_keys=True))


if __name__=="__main__":
    main()
