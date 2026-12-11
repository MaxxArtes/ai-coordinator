"""Held-out forecast selection with shadow observations for both models."""
from collections import Counter, defaultdict, deque, OrderedDict
import json
from statistics import median

from experiments.prefetch import PATTERNS, evaluate, series, best


def guarded(seed, pattern):
    keys=series(seed,pattern)
    train,evaluation=keys[:80],keys[80:]
    frozen=defaultdict(Counter)
    for a,b in zip(train,train[1:]):
        frozen[a][b]+=1
    recent=deque(zip(train[-41:],train[-40:]),maxlen=40)
    observations={k:deque(maxlen=18) for k in ("frozen","recent")}
    candidates={}
    selected=None
    cache=OrderedDict()
    useful=wasted=misses=switches=0
    choice=None
    for i,key in enumerate(evaluation):
        if key==selected:
            useful+=1
        else:
            wasted+=int(selected is not None)
            misses+=int(key not in cache)
        cache[key]=True
        cache.move_to_end(key)
        if len(cache)>8:
            cache.popitem(last=False)
        for name,candidate in candidates.items():
            if candidate is not None:
                observations[name].append(candidate==key)
        previous=evaluation[i-1] if i else train[-1]
        recent.append((previous,key))
        trans=Counter(b for a,b in recent if a==key)
        candidates={"frozen":best(frozen[key],2),"recent":best(trans,1)}
        ranking={}
        for name,candidate in candidates.items():
            evidence=observations[name]
            score=(sum(evidence)+1)/(len(evidence)+2)
            if candidate is not None and candidate not in cache and (
                    not evidence and name=="frozen" or score>=0.60):
                ranking[name]=score
        chosen=max(ranking,key=ranking.get) if ranking and i<len(evaluation)-1 else None
        switches+=int(choice is not None and chosen is not None and choice!=chosen)
        choice=chosen
        selected=candidates[chosen] if chosen else None
    return dict(wait_virtual=5*misses,io_units=5*misses+2*(useful+wasted),
                useful=useful,wasted=wasted,switches=switches)


def run():
    rows=[]
    policies=("off","frozen_transition","adaptive_transition","guarded")
    for p in PATTERNS:
        for seed in range(44800,44832):
            for policy in policies:
                row=guarded(seed,p) if policy=="guarded" else evaluate(seed,p,policy)
                rows.append(dict(pattern=p,seed=seed,policy=policy,**row))
    summary=[]
    for p in PATTERNS:
        for policy in policies:
            g=[r for r in rows if (r["pattern"],r["policy"])==(p,policy)]
            summary.append(dict(pattern=p,policy=policy,**{
                k:median(r[k] for r in g) for k in ("wait_virtual","io_units","useful","wasted")}))
    return {"rows":rows,"summary":summary}


if __name__=="__main__":
    print(json.dumps(run(),separators=(",",":")))
