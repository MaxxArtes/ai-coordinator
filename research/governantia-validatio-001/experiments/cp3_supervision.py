"""Model mandatory review as a separate service, never as an optional shortcut."""
from collections import deque
import random
from statistics import median


PROFILES={"steady":(1,1),"limited":(3,2),"intermittent":(1,3)}
POLICIES=("unlimited","compute","human","adaptive")
HORIZON=180


def simulate(seed,profile,policy,burst=False,horizon=HORIZON):
    rng=random.Random(seed)
    cadence,effort=PROFILES[profile]
    pending=deque()
    waiting=deque()
    running=[]
    completed=set()
    approved=set()
    epochs=[(i,i//(8 if burst else 2),rng.randint(2,6),rng.randint(1,3)*effort) for i in range(200)]
    review=None
    interruptions=expired=cpu=idle_with_backlog=maximum=0
    durations=[]
    end_to_end=[]
    computed_only_blocked=0
    for tick in range(horizon):
        for task in epochs:
            if task[1]==tick:
                pending.append(task)
        for job,end in list(running):
            if end==tick:
                running.remove((job,end))
                completed.add(job[0])
                waiting.append((job,tick))
                interruptions+=1
        if review is not None and review[2]==tick:
            job,ready,_=review
            approved.add(job[0])
            durations.append(tick-ready)
            end_to_end.append(tick-job[1])
            review=None
        if review is None and waiting and tick%cadence==0 and (
                profile!="intermittent" or tick%24<10):
            job,ready=waiting.popleft()
            review=(job,ready,tick+job[3])
        # Keep stale decisions in an explicit pending bucket; no approval is suppressed or fabricated.
        expired=sum(tick-end>30 for _,end in waiting)
        raw_limit=200 if policy=="unlimited" else 12
        limit=raw_limit
        if policy=="human":
            limit={"steady":5,"limited":3,"intermittent":4}[profile]
        if policy=="adaptive":
            recently=sum(1 for x in durations[-10:] if x<=12)
            limit=8 if recently>=7 and len(waiting)<4 else 4
        in_review=1 if review is not None else 0
        busy=len(running)
        can_start=raw_limit-busy if policy in ("unlimited","compute") else min(
            raw_limit-busy, limit-busy-len(waiting)-in_review)
        if pending and can_start<=0 and busy<12:
            idle_with_backlog+=1
        computed_only_blocked+=int(bool(pending and busy<12 and len(waiting)>12))
        for _ in range(min(max(0,can_start),len(pending))):
            job=pending.popleft()
            running.append((job,tick+job[2]))
        cpu+=len(running)
        maximum=max(maximum,len(waiting)+in_review)
        assert approved<=completed
    assert len(approved)+len(waiting)+int(review is not None)==len(completed)
    return {"seed":seed,"profile":profile,"policy":policy,"produced":len(completed),
            "approved":len(approved),"peak_pending_review":maximum,"review_delay":median(durations) if durations else None,
            "end_to_end_delay":median(end_to_end) if end_to_end else None,
            "interruptions_individual":2*interruptions,"interruptions_grouped":interruptions+(interruptions+3)//4,
            "unreviewed_end":len(completed-approved),"aged_pending_end":expired,
            "unadmitted_end":len(pending),"worker_ticks":cpu,
            "worker_ticks_on_pending_review":sum(epochs[k][2] for k in completed-approved),"idle_with_backlog_ticks":idle_with_backlog,
            "rework_proxy":expired,"compute_slack_review_backlog":computed_only_blocked}


def run():
    return [simulate(s,p,a) for s in range(46600,46632) for p in PROFILES for a in POLICIES]
