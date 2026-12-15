"""Ablate rank and reservation separately, with invariant replay (virtual ticks)."""
from collections import Counter, deque
from dataclasses import dataclass
import random


ARMS=("fifo","predicted","hybrid","calibrated","aging","reservation_only")
REGIMES=("accurate","partial","wrong","missing","shock")


@dataclass(frozen=True)
class Job:
    key:int
    at:int
    runtime:int
    demand:int
    estimate:float | None
    deadline:int
    allowed:bool
    expires:int


def fixture(seed,regime):
    rng=random.Random(seed)
    jobs=[]
    for i in range(90):
        t=i//3
        d=rng.randint(1,5)
        r=rng.randint(2,8)
        deadline=t+r+rng.randint(1,14)
        error=rng.choice((-2,-1,0,1,2))
        misleading=rng.choice((11,12,13,1))
        pred={"accurate":r,"partial":max(1,r+error),"wrong":misleading,"missing":None,
              "shock":r if i<36 else misleading}[regime]
        jobs.append(Job(i,t,r,d,pred,deadline,i%19!=0,t+5 if i%23==0 else 200))
    return jobs


def simulate(seed,regime,arm,*,jobs=None):
    jobs=fixture(seed,regime) if jobs is None else jobs
    arrivals={}
    for job in jobs:
        arrivals.setdefault(job.at,[]).append(job)
    last_arrival=max(arrivals)
    queue=[]
    active={}
    emitted=[]
    errors=deque(maxlen=12)
    stats=Counter()
    small=sum(j.allowed and j.demand<=2 for j in jobs)
    large=sum(j.allowed and j.demand>=4 for j in jobs)
    cap=12

    for t in range(max(j.expires for j in jobs)+max(j.runtime for j in jobs)+1):
        for j,end,amount in list(active.values()):
            if end==t:
                if j.estimate is not None:
                    errors.append(abs(j.estimate-j.runtime)/j.runtime)
                if t<j.expires:
                    emitted.append((t,"finish",j.key,amount))
                    stats["completed"]+=1
                    stats["on_time"]+=t<=j.deadline
                    stats["small"]+=j.demand<=2
                    stats["large"]+=j.demand>=4
                else:
                    stats["revoked_outputs"]+=1
                emitted.append((t,"release",j.key,amount))
                del active[j.key]
        for j in arrivals.get(t,()):
            if j.allowed:
                if len(queue)<45:
                    queue.append(j)
                else:
                    stats["queue_refused"]+=1
        queue=[j for j in queue if j.expires>t]
        observed_good=len(errors)>=5 and sum(errors)/len(errors)<=.25
        order=arm in ("predicted","hybrid","aging","protected") or (arm=="calibrated" and observed_good)
        stats["adapt_ticks"]+=bool(order and queue and any(j.estimate is not None for j in queue))

        def rank(j):
            if not order or j.estimate is None:
                return (0,j.at,j.key)
            score=j.deadline - (j.estimate if arm=="predicted" else 0)
            if arm in ("aging","protected") and t-j.at>=10:
                return (-1,j.at,j.key)
            return (0,score,j.key)

        q=[]
        ordered=sorted(queue,key=rank)
        for position,j in enumerate(ordered):
            remaining=cap-sum(k[2] for k in active.values())
            reserved=j.demand
            if arm=="reservation_only" and j.estimate is not None:
                reserved=max(j.demand,min(8,int(j.estimate)))
            if reserved>remaining:
                if arm=="protected" and j.demand>=4 and t-j.at>=10:
                    q.extend(ordered[position:])
                    break
                q.append(j)
                continue
            active[j.key]=(j,t+j.runtime,reserved)
            stats["reserved_ticks"]+=reserved*j.runtime
            emitted.append((t,"start",j.key,reserved))
        queue=q
        if t>last_arrival and not active and not queue:
            break
    return {**stats,"seed":seed,"regime":regime,"arm":arm,
            "small_rate":stats["small"]/small,"large_rate":stats["large"]/large,
            "trace":emitted}


def verify(seed,regime,trace,*,jobs=None):
    jobs={j.key:j for j in (fixture(seed,regime) if jobs is None else jobs)}
    active={}
    started=set()
    delivered=set()
    for tick,event,key,units in trace:
        j=jobs[key]
        if event=="start":
            assert j.allowed and j.at<=tick<j.expires and key not in started
            assert j.demand<=units and sum(u for _,u in active.values())+units<=12
            started.add(key)
            active[key]=(tick,units)
        elif event=="finish":
            began,amount=active[key]
            assert j.allowed and tick<j.expires and tick==began+j.runtime
            assert key not in delivered and amount==units
            delivered.add(key)
        elif event=="release":
            began,amount=active.pop(key)
            assert tick==began+j.runtime and amount==units
        else:
            raise AssertionError("unknown event")
    assert not active


def run():
    rows=[]
    for s in range(46500,46532):
        for r in REGIMES:
            for a in ARMS:
                x=simulate(s,r,a)
                verify(s,r,x.pop("trace"))
                rows.append(x)
    return rows
