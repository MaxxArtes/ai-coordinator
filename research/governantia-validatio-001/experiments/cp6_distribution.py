"""Discrete-event worker and ingress simulation with independent trace replay."""
from collections import deque
from dataclasses import dataclass
import gzip
from heapq import heappop, heappush
import json
from pathlib import Path
import random
from statistics import median


WORKERS = (1, 2, 4, 8, 16, 32)
REGIMES = ("diverse_cpu", "shared_ingress", "capacity_shock")
MODES = ("static", "dynamic", "adaptive", "adaptive_limit")
JOBS = 96


@dataclass(frozen=True)
class Job:
    work: int
    packet: int
    disconnect: bool


def fixture(seed, regime):
    rng = random.Random(seed)
    workers = [rng.choice((1, 2, 3, 5)) for _ in range(max(WORKERS))]
    jobs = [Job(rng.randrange(10, 61), rng.randrange(1, 6),
                rng.random() < (.30 if regime == "capacity_shock" else .09))
            for _ in range(JOBS)]
    return workers, jobs


def choose(now, mode, free, estimated_speed, work, home):
    if mode == "static":
        return home if home in free else None
    if mode == "dynamic":
        return min(free, default=None)
    return min(free, key=lambda worker: (work / estimated_speed[worker], worker), default=None)


def simulate(seed, nworkers, regime, mode):
    speeds, jobs = fixture(seed, regime)
    free = set()
    pending = deque()
    accepted = set()
    active = {}
    estimates = [2.0] * nworkers
    events = []
    trace, queue_wait, arrival_wait = [], [], []
    completion_age = []
    counter = 0
    now = network_available = 0
    ingress_cost = 3 if regime == "shared_ingress" else 1

    def schedule(tick, kind, *args):
        nonlocal counter
        heappush(events, (tick, counter, kind, args))
        counter += 1

    for key in range(len(jobs)):
        schedule(key // 2, "arrival", key)
    for worker in range(nworkers):
        schedule(2 + worker * ingress_cost * 2, "boot", worker)

    while events:
        now = events[0][0]
        while events and events[0][0] == now:
            _, _, kind, args = heappop(events)
            if kind == "boot":
                free.add(args[0])
            elif kind == "arrival":
                pending.append((args[0], 1))
            elif kind == "late":
                key, attempt, worker = args
                trace.append((now, "rejected", key, attempt, worker))
            elif kind == "finish":
                key, attempt, worker, elapsed = args
                assert active.pop(worker) == (key, attempt)
                assert key not in accepted
                trace.append((now, "published", key, attempt, worker))
                accepted.add(key)
                completion_age.append(now - key // 2)
                free.add(worker)
                estimates[worker] = .65 * estimates[worker] + .35 * jobs[key].work / elapsed
            elif kind == "stopped":
                key, attempt, worker = args
                assert active.pop(worker) == (key, attempt)
                trace.append((now, "stopped", key, attempt, worker))
                free.add(worker)
                pending.append((key, attempt + 1))
            else:
                assert kind == "wake"

        limit = nworkers
        if mode == "adaptive_limit" and len(queue_wait) >= 8:
            recent = median(queue_wait[-8:])
            if recent >= 15:
                limit = max(1, nworkers // 2)
        remaining = pending
        pending = deque()
        for key, attempt in remaining:
            if len(active) >= limit:
                pending.append((key, attempt))
                continue
            job = jobs[key]
            home = (key + attempt - 1) % nworkers
            worker = choose(now, mode, free, estimates, job.work, home)
            if worker is None:
                pending.append((key, attempt))
                continue
            if mode == "adaptive_limit" and network_available - now >= 20:
                pending.append((key, attempt))
                schedule(network_available - 19, "wake")
                continue
            free.remove(worker)
            active[worker] = (key, attempt)
            trace.append((now, "reserved", key, attempt, worker))
            transfer = max(now, network_available)
            queue_wait.append(transfer - now)
            if attempt == 1:
                arrival_wait.append(transfer - key // 2)
            network_available = transfer + job.packet * ingress_cost
            speed = speeds[worker]
            if regime == "capacity_shock" and network_available >= 90:
                speed = 6 - speed
            elapsed = (job.work + speed - 1) // speed
            end = network_available + elapsed
            if job.disconnect and attempt == 1:
                hold = 24 if regime == "capacity_shock" else 9
                schedule(end + hold, "stopped", key, attempt, worker)
                schedule(end + hold + 11, "late", key, attempt, worker)
            else:
                schedule(end, "finish", key, attempt, worker, elapsed)

    assert not pending and not active and len(accepted) == len(jobs)
    finished = max(tick for tick, state, *_ in trace if state == "published")
    return dict(seed=seed, workers=nworkers, regime=regime, mode=mode, complete=len(accepted),
                makespan=finished, ingress_wait=median(queue_wait), ingress_p95=p95(queue_wait),
                first_transfer_wait=median(arrival_wait), delivery_p95=p95(completion_age),
                attempts=len(queue_wait), stale_rejected=sum(e[1]=="rejected" for e in trace)), trace


def p95(samples):
    return sorted(samples)[(len(samples) * 95 - 1) // 100]


def audit(trace, workers):
    leased, current, finished = {}, {}, set()
    rejected = set()
    for tick, state, key, attempt, worker in trace:
        assert 0 <= worker < workers and tick >= key // 2
        if state == "reserved":
            assert worker not in leased and key not in finished
            if attempt == 1:
                assert key not in current
            else:
                assert current.get(key) == ("stopped", attempt - 1)
            leased[worker] = (key, attempt)
            current[key] = ("live", attempt)
        elif state == "rejected":
            assert attempt == 1 and current[key][0] in ("stopped", "live", "published")
            assert current[key] != ("live", attempt)
            assert key not in rejected
            rejected.add(key)
        else:
            assert leased.pop(worker) == (key, attempt)
            assert current[key] == ("live", attempt)
            assert state in ("stopped", "published")
            current[key] = (state, attempt)
            if state == "published":
                assert key not in finished
                finished.add(key)
    assert not leased and len(finished) == JOBS
    assert len(rejected) == sum(state=="stopped" for _,state,*_ in trace)


def run():
    rows = []
    for seed in range(48500, 48524):
        for units in WORKERS:
            for regime in REGIMES:
                for mode in MODES:
                    row, trace = simulate(seed, units, regime, mode)
                    audit(trace, units)
                    rows.append(row)
    return rows


if __name__ == "__main__":
    out = Path("data/cp6")
    out.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(run(), separators=(",", ":")).encode()
    (out / "distribution.json.gz").write_bytes(gzip.compress(payload, mtime=0))
