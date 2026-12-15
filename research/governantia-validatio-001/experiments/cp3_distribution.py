"""Synthetic distributed reads with a shared ingress bottleneck and worker drift."""
import json
import random


REGIMES=("compute","congested","drift")
MODES=("static","dynamic","adaptive")
SIZES=(1,2,4,8,16,32)


def simulate(seed,n,regime,mode):
    rng=random.Random(seed)
    nominal=[rng.choice((1,2,3,5)) for _ in range(32)]
    jobs=[(rng.randint(7,70),rng.randint(1,5),rng.random()<.12,rng.random()<.07)
          for _ in range(128)]
    ready=[0]*n
    learned=[1.0]*n
    ingress=n*(3 if regime=="congested" else 1)
    max_transfer=0
    attempts=0
    held_ticks=0
    found=[]
    intervals=[[] for _ in range(n)]
    for i,(work,packet,fail,retry_fail) in enumerate(jobs):
        release=i//2
        for a in range(2):
            if mode=="static":
                w=(i+a)%n
            elif mode=="dynamic":
                w=min(range(n),key=lambda k:(ready[k],k))
            else:
                w=min(range(n),key=lambda k:(max(ready[k],release,ingress)+work/learned[k],k))
            transfer=max(ingress,release)
            ingress=transfer+packet*(3 if regime=="congested" else 1)
            max_transfer=max(max_transfer,transfer-release)
            start=max(ready[w],ingress)
            speed=nominal[w]
            if regime=="drift" and i>=64:
                speed=6-speed
            wall=(work+speed-1)//speed
            end=start+wall
            attempts+=1
            disconnected=(fail if a==0 else retry_fail)
            if disconnected:
                hold=18 if regime=="congested" else 8
                end+=hold
                release=end
                held_ticks+=hold
            else:
                found.append(i)
                learned[w]=.65*learned[w]+.35*(work/wall)
            intervals[w].append((start,end))
            ready[w]=end
            if not disconnected:
                break
    assert len(found)==len(set(found))
    assert all(prev[1]<=nxt[0] for group in intervals for prev,nxt in zip(group,group[1:]))
    return dict(seed=seed,workers=n,regime=regime,mode=mode,complete=len(found),
                makespan=max(ready),ingress_wait_max=max_transfer,attempts=attempts,
                held_ticks=held_ticks,duplicates=len(found)-len(set(found)))


def run():
    return [simulate(seed,n,regime,mode) for seed in range(46800,46832) for n in SIZES
            for regime in REGIMES for mode in MODES]


if __name__=="__main__":
    print(json.dumps(run(),separators=(",",":")))
