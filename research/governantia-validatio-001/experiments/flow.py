"""Synthetic notifications. Approval and hard safety events always stay individual."""
from collections import Counter,defaultdict
import random


def run_case(seed,regime,mode):
    rng=random.Random(seed)
    stream=[(t//(8 if regime=="burst" else 2),i%8,t,
            rng.choices(("informative","warning","approval","critical"),
                        weights=(72,13,10,5) if regime!="approval_peak" else (45,10,37,8))[0])
            for t,i in enumerate(rng.randrange(24) for _ in range(240))]
    delivered=[]
    batches=defaultdict(list)
    for tick,topic,id,kind in stream:
        required=kind in ("approval","critical")
        if mode=="individual" or required or kind=="warning" and mode!="personalized":
            delivered.append((tick,[id]))
        else:
            window={"panel":3,"grouped":6,"personalized":4}[mode]
            end=tick//window*window+window
            batches[(end, topic if mode!="panel" else 0)].append(id)
    delivered.extend((tick,ids) for (tick,_),ids in batches.items())
    required={ident:tick for tick,_,ident,kind in stream if kind in ("approval","critical")}
    seen=Counter()
    deadline=[]
    times={ident:tick for tick,_,ident,_ in stream}
    for tick,group in delivered:
        for ident in group:
            seen[ident]+=1
            if ident in required:
                assert len(group)==1 and required[ident]==tick
            deadline.append(tick-times[ident])
    assert len(seen)==240 and all(v==1 for v in seen.values())
    return dict(seed=seed,regime=regime,mode=mode,signals=len(delivered),
                mandatory=len(required),max_delay=max(deadline),all_delivered=True)


def run():
    return [run_case(seed,regime,mode) for seed in range(46200,46232)
            for regime in ("routine","burst","approval_peak")
            for mode in ("individual","panel","grouped","personalized")]
