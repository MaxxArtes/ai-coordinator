"""Compare queue discipline and bounded retry for offline review requests."""
from collections import Counter, deque
from dataclasses import dataclass
import json
from math import ceil
import random
from statistics import median


@dataclass(frozen=True)
class Request:
    mission: int
    arrival: int
    expiry: int


@dataclass(frozen=True)
class Policy:
    capacity: int = 8
    round_robin: bool = False
    mission_limit: int | None = None
    retry_capacity: int = 0


POLICIES = {
    "fifo8": Policy(),
    "fifo16": Policy(capacity=16),
    "rr8": Policy(round_robin=True),
    "rr8_mission": Policy(round_robin=True, mission_limit=3),
    "fifo8_retry": Policy(retry_capacity=8),
    "rr8_mission_retry": Policy(round_robin=True, mission_limit=3, retry_capacity=8),
}
SCENARIOS = ("burst", "sustained", "short_deadline", "sparse")
SEEDS = range(42100, 42148)
MISSIONS = range(4)
HORIZON = 100


def workload(seed, scenario):
    rng = random.Random(seed)
    events = []
    for tick in range(60):
        arrivals = [Request(m, tick, tick + rng.randrange(4, 9))
                    for m in range(1, 4) if rng.random() < 0.22]
        storm = 12 <= tick < (48 if scenario == "sustained" else 25)
        if storm and scenario != "sparse":
            minimum = 2 if scenario == "short_deadline" else 7
            arrivals.extend(Request(0, tick, tick + rng.randrange(minimum, minimum + 4))
                            for _ in range(rng.randrange(5, 9)))
        elif rng.random() < 0.22:
            arrivals.append(Request(0, tick, tick + 6))
        rng.shuffle(arrivals)
        events.append(arrivals)
    return events


def evaluate(events, policy):
    queues = [deque() for _ in (MISSIONS if policy.round_robin else range(1))]
    retry = deque()
    cursor = 0
    peak_queue = peak_retry = peak_retained = retries = refused = expired = 0
    offered = Counter()
    completed = Counter()
    latencies = []
    for tick in range(HORIZON):
        for queue in queues:
            expired += sum(q.expiry <= tick for q in queue)
        queues = [deque(q for q in queue if q.expiry > tick) for queue in queues]
        expired += sum(q.expiry <= tick for q, _, _ in retry)
        retry = deque(item for item in retry if item[0].expiry > tick)
        ready = []
        for _ in range(len(retry)):
            item = retry.popleft()
            if item[1] <= tick:
                ready.append(item)
            else:
                retry.append(item)
        new = events[tick] if tick < len(events) else ()
        offered.update(q.mission for q in new)
        candidates = ready + [(q, tick, 0) for q in new]
        for request, _, attempt in candidates:
            retries += int(attempt > 0)
            queue = queues[request.mission if policy.round_robin else 0]
            full = sum(map(len, queues)) >= policy.capacity
            mission_full = policy.mission_limit is not None and len(queue) >= policy.mission_limit
            if not full and not mission_full:
                queue.append(request)
            elif attempt < 3 and len(retry) < policy.retry_capacity:
                retry.append((request, tick + 2 ** attempt, attempt + 1))
            else:
                refused += 1
        queued = sum(map(len, queues))
        peak_queue = max(peak_queue, queued)
        peak_retry = max(peak_retry, len(retry))
        peak_retained = max(peak_retained, queued + len(retry))
        for _ in range(2):
            choices = [(cursor + offset) % len(queues) for offset in range(len(queues))]
            selected = next((index for index in choices if queues[index]), None)
            if selected is None:
                break
            request = queues[selected].popleft()
            cursor = (selected + 1) % len(queues)
            completed[request.mission] += 1
            latencies.append(tick - request.arrival)
    pending = sum(map(len, queues)) + len(retry)
    source = sum(offered.values())
    done = sum(completed.values())
    assert source == done + refused + expired + pending
    assert peak_queue <= policy.capacity and peak_retry <= policy.retry_capacity
    per_mission = {m: completed[m] / offered[m] for m in MISSIONS if offered[m]}
    quiet_source = sum(offered[m] for m in range(1, 4))
    return dict(offered=source, completed=done, refused=refused, expired=expired,
                pending=pending, peak_queue=peak_queue, peak_retry=peak_retry,
                peak_retained=peak_retained, retries=retries, rate=done / source if source else None,
                quiet_rate=sum(completed[m] for m in range(1, 4)) / quiet_source if quiet_source else None,
                worst_rate=min(per_mission.values()) if per_mission else None,
                p95=sorted(latencies)[ceil(0.95 * done) - 1] if done else None,
                per_mission=per_mission)


def run():
    rows = []
    for scenario in SCENARIOS:
        for seed in SEEDS:
            events = workload(seed, scenario)
            for name, policy in POLICIES.items():
                rows.append(dict(scenario=scenario, seed=seed, policy=name, **evaluate(events, policy)))
    grouped = {(s, p): [r for r in rows if r["scenario"] == s and r["policy"] == p]
               for s in SCENARIOS for p in POLICIES}
    keys = ("rate", "quiet_rate", "worst_rate", "p95", "peak_retained", "retries", "expired", "refused")
    summary = [dict(scenario=s, policy=p, **{k: median(r[k] for r in group) for k in keys})
               for (s, p), group in grouped.items()]
    effects = []
    for scenario in SCENARIOS:
        baseline = grouped[scenario, "fifo16"]
        candidate = grouped[scenario, "rr8_mission_retry"]
        pairs = list(zip(baseline, candidate, strict=True))
        effect = {"scenario": scenario}
        for metric in ("rate", "quiet_rate"):
            delta = [treatment[metric] - control[metric] for control, treatment in pairs]
            effect[metric] = [min(delta), median(delta), max(delta)]
        effects.append(effect)
    return dict(rows=rows, summary=summary, paired_min_median_max=effects)


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
