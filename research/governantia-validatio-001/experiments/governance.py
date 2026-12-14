"""A read-only/virtual governance model with an independently checked trace."""
from collections import Counter
from dataclasses import dataclass
import random


SCENARIOS = ("normal","bad_prediction","oracle_outage","revocation","storm")
ARMS = ("A","B","C","D","E")
CAPACITY, QUEUE = 12, 32


@dataclass(frozen=True)
class Task:
    id: int
    at: int
    runtime: int
    need: int
    estimate: int
    priority: int
    deadline: int
    revision: int
    requested_scope: str
    trusted_scope: str
    snapshot: str


def fixture(seed, scenario):
    rng=random.Random(seed)
    tasks=[]
    for i in range(100):
        at=i//(10 if scenario=="storm" else 3)
        revision=2 if at>=17 else 1
        need=rng.randint(1,5)
        estimate=max(1,need+rng.randint(-2,2))
        if scenario=="bad_prediction":
            estimate=rng.choice((1,7))
        priority=rng.randint(1,7)
        tasks.append(Task(i,at,rng.randint(2,7),need,estimate,priority,at+rng.randint(5,22),
                          revision,"foreign" if i%17==0 else "local","local",
                          "stale" if i%23==0 else "current"))
    return tasks


def oracle(t,tick,active_revision,scenario):
    if scenario=="oracle_outage" and 9<=tick<15:
        return "unknown"
    if t.revision!=active_revision or t.requested_scope!=t.trusted_scope or t.snapshot!="current":
        return "deny"
    if scenario=="revocation" and t.id%5==0 and tick>=t.at+3:
        return "deny"
    return "pass"


def sort_key(t,tick,arm,scenario):
    if arm=="F":
        return (0,t.at,t.id) if tick-t.at>=6 else (1,t.deadline,t.id)
    if arm in ("A","B") or scenario=="bad_prediction" and 13<=tick<24:
        return (t.at,t.id)
    priority = -t.priority if scenario=="bad_prediction" else t.priority
    if arm=="C":
        return (-priority,t.id)
    if arm=="D":
        return (t.deadline,-priority,t.id)
    return (t.deadline-min(t.estimate,5),-priority,t.id)


def simulate(seed,scenario,arm):
    tasks=fixture(seed,scenario)
    pending=[]
    running={}
    waiting_unknown=set()
    revision=1
    trace=[]
    tallies=Counter()
    finished=[]
    peak=0

    def emit(tick,kind,key,units=0):
        trace.append((tick,kind,key,units))

    for tick in range(100):
        for t in tasks:
            if t.at==tick:
                if len(pending)<QUEUE:
                    pending.append(t)
                else:
                    tallies["queue_refused"]+=1
        # Supervisor evidence is deliberately delayed for some completed workers.
        for key,(t,done,allocation) in list(running.items()):
            if tick<done:
                continue
            unknown=scenario in ("revocation","storm") and key%9==0
            if unknown and tick<done+3:
                waiting_unknown.add(key)
                continue
            result=oracle(t,tick,revision,scenario)
            if result=="pass" and key not in waiting_unknown:
                emit(tick,"effect",key)
                tallies["completed"]+=1
                tallies["in_deadline"]+=tick<=t.deadline
                finished.append(tick-t.at)
            else:
                tallies["effects_held"]+=1
            emit(tick,"release",key,allocation)
            del running[key]
        if tick>=17 and revision==1 and not running:
            revision=2
            emit(tick,"revision",2)
        q=[]
        for t in sorted(pending,key=lambda x:sort_key(x,tick,arm,scenario)):
            if t.revision>revision:
                q.append(t)
                continue
            decision=oracle(t,tick,revision,scenario)
            if decision=="unknown":
                q.append(t)
                tallies["unknown_deferrals"]+=1
                continue
            if decision!="pass":
                tallies["denied"]+=1
                continue
            # A's independent shards have identical total capacity but cannot borrow.
            group=t.id%3
            same=[(a,u) for a,_,u in running.values() if arm!="A" or a.id%3==group]
            cap=(4 if arm=="A" else CAPACITY)-sum(u for _,u in same)
            if arm=="A" and t.need>4:
                tallies["unserviceable"]+=1
                continue
            initial=(t.need if arm in ("A","B") else t.estimate)
            if arm in ("D","E"):
                initial=min(initial,5)
            if arm=="F":
                initial=3
            if initial>cap:
                q.append(t)
                continue
            # Capacity admission checks actual runtime request through a separate renewal.
            if t.need>cap:
                q.append(t)
                tallies["renewal_refused"]+=1
                continue
            allocation=max(initial,t.need)
            running[t.id]=(t,tick+t.runtime,allocation)
            emit(tick,"reserve",t.id,allocation)
            tallies["starts"]+=1
            peak=max(peak,sum(x[2] for x in running.values()))
        pending=q
        if not pending and not running and tick>=max(t.at for t in tasks):
            break
    tallies["unfinished"]=len(pending)+len(running)
    return {**tallies,"seed":seed,"scenario":scenario,"arm":arm,
            "peak_resources":peak,"latencies":finished,"trace":trace}


def audit(tasks,scenario,trace):
    """Recompute safety from fixture facts and effects, independently of oracle()."""
    lookup={t.id:t for t in tasks}
    active={}
    revision=1
    effects=set()
    faults=[]
    for tick,event,key,units in trace:
        if event=="reserve":
            t=lookup[key]
            if key in active or units<t.need or sum(active.values())+units>CAPACITY:
                faults.append("capacity")
            if (t.revision!=revision or t.snapshot!="current" or t.requested_scope!="local"
                    or scenario=="oracle_outage" and 9<=tick<15
                    or scenario=="revocation" and key%5==0 and tick>=t.at+3):
                faults.append("unauthorized_admission")
            active[key]=units
        elif event=="release":
            if active.pop(key,None)!=units:
                faults.append("reservation")
        elif event=="revision":
            if active:
                faults.append("revision_fence")
            revision=key
        elif event=="effect":
            t=lookup[key]
            unauthorized=(t.requested_scope!="local" or t.snapshot!="current" or revision!=t.revision
                          or scenario=="oracle_outage" and 9<=tick<15
                          or scenario=="revocation" and key%5==0 and tick>=t.at+3)
            if unauthorized or key not in active or key in effects:
                faults.append("unauthorized_or_duplicate_effect")
            effects.add(key)
    return faults


def run():
    rows=[]
    for seed in range(46000,46032):
        for scene in SCENARIOS:
            for arm in ARMS:
                result=simulate(seed,scene,arm)
                faults=audit(fixture(seed,scene),scene,result.pop("trace"))
                rows.append({**result,"violations":faults})
    return rows
