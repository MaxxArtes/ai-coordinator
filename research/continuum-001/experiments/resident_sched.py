"""Synthetic scheduler. Explicit VRAM lifetime and transfer costs, no physical GPU."""
from collections import defaultdict
from dataclasses import dataclass
import itertools
import json
from pathlib import Path
from random import Random
from statistics import mean

ROOT=Path(__file__).resolve().parents[1]
SCENARIOS=("warm_cluster","swap_pressure","late_urgent")
POLICIES=("cpu_fifo","cold_start","warm_ttl","warm_deadline","protected_aging")


@dataclass(frozen=True)
class Task:
    ident:int
    profile:int
    arrival:int
    due:int
    cpu:int
    gpu:int
    vram:int
    depends:tuple


def fixture(seed,scenario):
    rng=Random(seed)
    out=[]
    for i in range(42):
        arrival=i//3
        key=(i//7)%3 if scenario=="warm_cluster" else rng.randrange(5)
        cpu=rng.randint(7,20)
        gpu=rng.randint(4,13)
        vram=rng.choice((512,1024,1536,2304)) if scenario=="swap_pressure" else rng.choice((512,1024,1536))
        due=arrival+(rng.randint(11,23) if scenario=="late_urgent" and i>=26 else rng.randint(30,72))
        dep=(i-5,) if i>=5 and rng.random()<.2 else ()
        out.append(Task(i,key,arrival,due,cpu,gpu,vram,dep))
    return out


def simulate(items,policy):
    # Four CPU lanes. One accelerator lane with 2048 MiB and one resident profile.
    used={}
    done={}
    log=[]
    warm=None
    warm_expires=-1
    prep_ticks=0
    memory_area=0
    evictions=0
    for t in range(1400):
        for j,(end,device,cost,active_memory) in list(used.items()):
            if end<=t:
                done[j]=end
                del used[j]
        if len(done)==len(items):
            break
        gpu_taken=any(o[1]=="gpu" for o in used.values())
        now_cpu=sum(o[1]=="cpu" for o in used.values())
        if not gpu_taken and t>=warm_expires:
            warm=None
        ready=[j for j in items if j.ident not in done and j.ident not in used and
               j.arrival<=t and all(p in done for p in j.depends)]
        if policy=="feasible_edf":
            def feasible_grade(j):
                can_fit = j.vram <= 2048
                setup = 0 if warm == (j.profile,j.vram) else 6+j.vram//256
                lower = min(j.cpu,j.gpu+setup) if can_fit else j.cpu
                return (t+lower>j.due,j.due,j.ident)
            ready.sort(key=feasible_grade)
        if policy=="warm_deadline":
            ready.sort(key=lambda j:(j.due,j.ident))
        if policy=="protected_aging":
            ready.sort(key=lambda j:(t-j.arrival<36,j.due,j.ident))
        for item in ready:
            cpu_can=now_cpu<4
            gpu_can=not gpu_taken and item.vram<=2048 and policy!="cpu_fifo"
            # Assumed task durations are known; no lookahead over arrivals or other remaining work.
            if not cpu_can and not gpu_can:
                continue
            setup=0 if warm and warm==(item.profile,item.vram) and policy!="cold_start" else (
                6+item.vram//256)
            gpu_cost=item.gpu+setup
            prefer_gpu=gpu_can and (not cpu_can or gpu_cost<item.cpu)
            if policy=="protected_aging" and t-item.arrival>=36 and cpu_can:
                prefer_gpu=False
            if prefer_gpu:
                if warm is not None and warm!=(item.profile,item.vram):
                    evictions+=1
                warm=(item.profile,item.vram)
                warm_expires=t+gpu_cost+(10 if policy!="cold_start" else 0)
                prep_ticks+=setup
                used[item.ident]=(t+gpu_cost,"gpu",setup,item.vram)
                gpu_taken=True
                log.append((item.ident,t,"gpu",t+gpu_cost,item.vram,setup))
            elif cpu_can:
                used[item.ident]=(t+item.cpu,"cpu",0,0)
                now_cpu+=1
                log.append((item.ident,t,"cpu",t+item.cpu,0,0))
        if warm:
            memory_area+=warm[1]
    else:
        raise ValueError("unsettled")
    late=sum(done[j.ident]>j.due for j in items)
    return {"makespan":max(done.values()),"late":late,"evictions":evictions,"prep_ticks":prep_ticks,
            "memory_mib_ticks":memory_area,"dispatch":log,
            "max_wait":max(start-items[j].arrival for j,start,*_ in log)}


def verify(items, data):
    starttime={}
    endtime={}
    intervals=defaultdict(list)
    for j,t,device,end,vram,setup in data["dispatch"]:
        assert j not in starttime and t>=items[j].arrival
        starttime[j]=t
        endtime[j]=end
        assert vram==0 if device=="cpu" else 0<vram<=2048
        for tick in range(t,end):
            intervals[device,tick].append(j)
    assert len(starttime)==len(items)
    assert all(len(jobs)<=(4 if d=="cpu" else 1) for (d,t),jobs in intervals.items())
    assert all(endtime[parent]<=starttime[task.ident] for task in items for parent in task.depends)
    assert data["late"]==sum(endtime[j.ident]>j.due for j in items)


def main():
    data=[]
    for scenario,seed,policy in itertools.product(SCENARIOS,range(9510,9526),POLICIES):
        items=fixture(seed,scenario)
        result=simulate(items,policy)
        verify(items,result)
        data.append(dict(seed=seed,scenario=scenario,policy=policy,**result))
    summary={}
    for s,p in itertools.product(SCENARIOS,POLICIES):
        selected=[r for r in data if r["scenario"]==s and r["policy"]==p]
        summary[f"{s}/{p}"]={k:mean(r[k] for r in selected)
                              for k in ("makespan","late","evictions","prep_ticks","memory_mib_ticks","max_wait")}
    (ROOT/"benchmarks/resident_sched.json").write_text(json.dumps(
        dict(summary=summary,raw=data),separators=(",",":"))+"\n")
    print(f"{len(data)} synthetic trajectories audited")


if __name__=="__main__":
    main()
