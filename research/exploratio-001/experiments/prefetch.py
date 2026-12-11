"""Forecast next synthetic symbol from previously observed transitions."""
from collections import Counter, defaultdict, OrderedDict
import json
import random
from statistics import median


STRATEGIES = ("off","popularity","frozen_transition","adaptive_transition")
PATTERNS = ("stable","drift","noise","novel")


def series(seed, scenario, count=240):
    rng = random.Random(seed)
    if scenario == "novel":
        return list(range(count))
    if scenario == "noise":
        return [rng.randrange(48) for _ in range(count)]
    direction = 1
    keys = [rng.randrange(32)]
    for i in range(1,count):
        if scenario == "drift" and i == 120:
            direction = -1
        step = direction if rng.random()<0.91 else rng.randrange(1,32)
        keys.append((keys[-1]+step)%32)
    return keys


def best(counts, minimum):
    if not counts or sum(counts.values()) < minimum:
        return None
    key, n = counts.most_common(1)[0]
    return key if n/sum(counts.values())>=0.55 else None


def evaluate(seed,scenario,policy):
    keys=series(seed,scenario)
    training, evaluation=keys[:80],keys[80:]
    popular=Counter(training)
    trans=defaultdict(Counter)
    for a,b in zip(training,training[1:]):
        trans[a][b]+=1
    cache=OrderedDict()
    predicted=None
    useful=waste=misses=cache_hits=0

    def insert(key):
        cache[key]=True
        cache.move_to_end(key)
        if len(cache)>8:
            cache.popitem(last=False)

    for tick,current in enumerate(evaluation):
        if current==predicted:
            useful+=1
            insert(current)
        else:
            waste+=int(predicted is not None)
            if current in cache:
                cache_hits+=1
                cache.move_to_end(current)
            else:
                misses+=1
                insert(current)
        if policy=="adaptive_transition" and tick>0:
            previous=evaluation[tick-1]
            if tick%20==0:
                # Overwrite history from observed transitions only.
                recent=(training+evaluation[:tick+1])[-41:]
                trans=defaultdict(Counter)
                for a,b in zip(recent,recent[1:]):
                    trans[a][b]+=1
            else:
                trans[previous][current]+=1
        if tick==len(evaluation)-1 or policy=="off":
            predicted=None
        elif policy=="popularity":
            predicted=popular.most_common(1)[0][0]
        else:
            predicted=best(trans[current], 2)
        if predicted in cache:
            predicted=None
    assert useful+misses+cache_hits==len(evaluation)
    # Each demand miss costs 5 waiting ticks, prefetch is out-of-band and
    # consumes 2 I/O units even if wrong. Prefetch collisions are not modeled.
    return dict(misses=misses,useful=useful,wasted=waste,cache_hits=cache_hits,
                wait_virtual=5*misses,io_units=5*misses+2*(useful+waste),
                demand=len(evaluation))


def run():
    rows=[dict(seed=s,pattern=p,policy=a,**evaluate(s,p,a)) for s in range(44600,44632)
          for p in PATTERNS for a in STRATEGIES]
    keys=("misses","useful","wasted","wait_virtual","io_units")
    summary=[]
    for p in PATTERNS:
        for a in STRATEGIES:
            g=[r for r in rows if (r["pattern"],r["policy"])==(p,a)]
            summary.append(dict(pattern=p,policy=a,**{k:median(r[k] for r in g) for k in keys}))
    return {"rows":rows,"summary":summary}


if __name__=="__main__":
    print(json.dumps(run(),separators=(",",":")))
