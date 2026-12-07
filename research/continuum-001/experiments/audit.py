"""Independent evidence reader. Reconstructs trial populations and pools raw timings."""
import hashlib
import json
from math import ceil
from pathlib import Path
from statistics import mean

ROOT=Path(__file__).resolve().parents[1]


def read(name):
    return json.loads((ROOT/"benchmarks"/name).read_bytes())


def audit():
    checks={}
    for file, expected in (("hooks.json",98),("compiled_hooks.json",126)):
        source=read(file)
        assert len(source["raw"])==expected
        found={}
        for row in source["raw"]:
            k=row["size"],row["mode"]
            if k not in found:
                found[k]=[]
            assert len(row["latency_ms"])==row["request_count"]
            assert min(row["latency_ms"])>=0 and row["request_bytes"]>row["response_bytes"]
            found[k].extend(row["latency_ms"])
        for (size,mode),samples in found.items():
            exact95=sorted(samples)[ceil(.95*len(samples))-1]
            published=source["summary"][str(size)][mode] if file=="hooks.json" else source["summary"][f"{size}/{mode}"]
            assert abs(published["p95_ms"]-exact95)<1e-12
            assert abs(published["mean_ms"]-mean(samples))<1e-12
        checks[file]={"trials":expected,"replies":sum(len(v) for v in found.values())}
    contention=read("hook_contention.json")
    assert len(contention["raw"])==72
    for key, summary in contention["summary"].items():
        group=[r for r in contention["raw"] if f"{r['language']}/{r['workers']}/{r['interval_us']}"==key]
        assert len(group)==6
        assert all(len(r["samples"])==256 and sorted(r["samples"])[243]==r["p95_queue_to_reply_ms"] for r in group)
    checks["hook_contention.json"]={"trials":72,"replies":18432}
    faults=read("receipt_crashes.json")
    assert len(faults)==21 and all(x["after"]=={"outbox":"acknowledged","effects":1} for x in faults)
    before={r["point"]:r["before"] for r in faults}
    assert before=={"before_deliver":{"outbox":"pending","effects":0},
                   "after_deliver":{"outbox":"pending","effects":1},
                   "after_acknowledge":{"outbox":"acknowledged","effects":1}}
    checks["receipt_crashes.json"]={"recoveries":21}
    cases=read("model_fingerprint.json")
    a={x["seed"] for x in cases if x["suite"]=="development"}
    b={x["seed"] for x in cases if x["suite"]=="public_holdout"}
    assert len(cases)==120 and not (a&b) and all(x["control_valid"] and x["corrupt_rejected"] for x in cases)
    checks["model_fingerprint.json"]={"controls":240}
    for name, n in (("resident_sched.json",240),("scheduling_followup.json",64)):
        raw=read(name)["raw"]
        assert len(raw)==n
        for r in raw:
            starts={}
            occupancy={}
            for item,t,device,end,memory,setup in r["dispatch"]:
                assert item not in starts and end>t
                starts[item]=t
                for k in range(t,end):
                    occupancy[k,device]=occupancy.get((k,device),0)+1
                assert memory<=2048
            assert len(starts)==42 and all(value<=(4 if device=="cpu" else 1)
                                            for (t,device),value in occupancy.items())
            assert r["makespan"]==max(a[3] for a in r["dispatch"])
        checks[name]={"replayed":n}
    drift=read("drift.json")
    assert len(drift["raw"])==512
    assert all(r["success"]+r["fail"]==240 and r["unsafe"]==0 and r["mandatory_unknown_ticks"]==15
               for r in drift["raw"])
    for row in (r for r in drift["raw"] if r["trace"]):
        assert not any(active and not verified for _,active,_,verified in row["trace"])
        assert row["success"]==sum(ok for _,_,ok,_ in row["trace"])
    checks["drift.json"]={"simulations":512}
    t=read("telemetry_transport.json")
    assert len(t["raw"])==18 and all(row["wire_bytes"]>0 and row["transactions"]>=1 for row in t["raw"])
    checks["telemetry_transport.json"]={"trials":18}
    return {name:values|{"sha256":hashlib.sha256((ROOT/"benchmarks"/name).read_bytes()).hexdigest()}
            for name,values in checks.items()}


if __name__=="__main__":
    result=audit()
    print(json.dumps(result,indent=2))
