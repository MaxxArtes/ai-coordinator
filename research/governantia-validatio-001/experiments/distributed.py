"""Discrete-event distributed scheduler. All clocks and hosts are synthetic."""
from collections import Counter
import heapq
import random


def simulate(seed,workers,mode):
    rng=random.Random(seed)
    durations=[rng.randint(4,65) for _ in range(256)]
    speeds=[rng.choice((1,2,4)) for _ in range(workers)]
    # Failure schedules are pre-drawn per job/attempt, independent of arm.
    fault=[[rng.random()<.13 for _ in range(2)] for _ in durations]
    availability=[(0,i) for i in range(workers)]
    heapq.heapify(availability)
    history=[1.0]*workers
    finishes=[]
    intervals=[[] for _ in range(workers)]
    metrics=Counter()
    for job,cost in enumerate(durations):
        attempts=0
        for a in range(2):
            if mode=="static":
                index=(job+a)%workers
                j=next(i for i,item in enumerate(availability) if item[1]==index)
                start,w=availability.pop(j)
                heapq.heapify(availability)
            elif mode=="adaptive":
                j=min(range(len(availability)),key=lambda i:(availability[i][0]+
                      cost/history[availability[i][1]],availability[i][1]))
                start,w=availability.pop(j)
                heapq.heapify(availability)
            else:
                start,w=heapq.heappop(availability)
            start=max(start,attempts)
            runtime=(cost+speeds[w]-1)//speeds[w]
            metrics["dispatches"]+=1
            metrics["leased_ticks"]+=runtime
            end=start+runtime
            if fault[job][a]:
                # Keep reservation until fixture confirms death, even after lost contact.
                end+=9
                metrics["quarantine_ticks"]+=9
                metrics["failed_attempts"]+=1
                attempts=end
                intervals[w].append((start,end))
                heapq.heappush(availability,(end,w))
                continue
            finishes.append((job,end))
            intervals[w].append((start,end))
            history[w]=(history[w]*2+cost/runtime)/3
            heapq.heappush(availability,(end,w))
            break
    overlapping=sum(old[1]>new[0] for worker in intervals for old,new in zip(worker,worker[1:]))
    unique=len({job for job,_ in finishes})
    assert not overlapping and len(finishes)==unique
    return dict(metrics,seed=seed,workers=workers,mode=mode,
                complete=unique,makespan=max(t for t,_ in availability),
                duplicate=len(finishes)-unique,overlapping_leases=overlapping)


def run():
    return [simulate(seed,n,mode) for seed in range(46100,46132)
            for n in (1,2,4,8,16,32) for mode in ("central","static","adaptive")]
