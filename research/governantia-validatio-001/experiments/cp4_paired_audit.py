"""Seed-paired uncertainty and contract checks over saved evidence only."""
from collections import Counter
import gzip
import json
from pathlib import Path
import random
from statistics import median


ROOT=Path("data/cp3")


def read(name):
    path=ROOT/name
    data=path.read_bytes()
    return json.loads(gzip.decompress(data) if path.suffix==".gz" else data)


def compare(rows,baseline,treatment,metric,label="arm"):
    index={}
    for row in rows:
        key=(row["seed"],row[label])
        assert key not in index
        index[key]=row
    seeds=sorted({x[0] for x in index})
    differences=[index[(seed,treatment)].get(metric,0)-index[(seed,baseline)].get(metric,0) for seed in seeds]
    rng=random.Random(47100)
    samples=sorted(median(rng.choices(differences,k=len(differences))) for _ in range(2000))
    return dict(baseline=baseline,treatment=treatment,metric=metric,n=len(differences),
                paired_median=median(differences),interval=[samples[49],samples[1949]],
                improved=sum(x>0 for x in differences),worsened=sum(x<0 for x in differences))


def run():
    gov=read("governance.json.gz")
    human=read("human_holdout.json.gz")
    traffic=read("sqlite.json.gz")
    distro=read("dist.json.gz")
    mem=read("memory.json.gz")
    assert (len(gov),len(human),len(distro),len(mem))==(960,768,1728,144)
    assert len(traffic["traffic"])==36 and len(traffic["interruption"])==16
    assert all(r["approved"]<=r["produced"] for r in human)
    assert all(r["queries"]>=r["reused"]+r["denied"] for r in mem)
    assert not any(r["wrong"] for r in mem if r["policy"]=="verified")
    assert not any(r["duplicates"] for r in distro)
    stock=[r for r in human if r["profile"]=="limited" and r["horizon"]==480]
    cases=[]
    for regime in ("accurate","wrong","shock"):
        g=[r for r in gov if r["regime"]==regime]
        for strategy in ("calibrated","aging","reservation_only"):
            cases.append(dict(regime=regime,**compare(g,"fifo",strategy,"on_time")))
    for metric in ("approved","end_to_end_delay","worker_ticks"):
        cases.append(dict(regime="limited_480",**compare(stock,"compute","human",metric,"policy")))
    hist=read("historical_token_controls.json")["rows"]
    return dict(effects=cases,historical_run_counts=dict(Counter(r["campaign"] for r in hist)))


if __name__=="__main__":
    print(json.dumps(run(),indent=2))
