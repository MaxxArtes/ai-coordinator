"""Apply publication-after-completion to synthetic parallel reads."""
from collections import deque
import heapq
import itertools
import json
import random
from statistics import median


def evaluate(seed, repeat, burst, coalesce):
    rng = random.Random(seed)
    tasks = deque((i // 12 if burst else i * 3, rng.randrange(6) if repeat else i, i)
                  for i in range(120))
    waiting = deque()
    active = []
    published = set()
    in_flight = {}
    serials = itertools.count()
    latencies = []
    calculations = joins = 0
    tick = 0
    while tasks or waiting or active:
        while active and active[0][0] <= tick:
            end, _, key, observers = heapq.heappop(active)
            published.add(key)
            in_flight.pop(key, None)
            latencies.extend(end - arrival for arrival, _ in observers)
        while tasks and tasks[0][0] <= tick:
            waiting.append(tasks.popleft())
        remaining = deque()
        while waiting:
            arrival, key, task = waiting.popleft()
            if key in published:
                latencies.append(tick - arrival)
            elif coalesce and key in in_flight:
                in_flight[key].append((arrival, task))
                joins += 1
            elif len(active) < 4:
                observers = [(arrival, task)]
                if coalesce:
                    in_flight[key] = observers
                heapq.heappush(active, (tick + 8, next(serials), key, observers))
                calculations += 1
            else:
                remaining.append((arrival, key, task))
        waiting = remaining
        event_times = ([tasks[0][0]] if tasks else []) + ([active[0][0]] if active else [])
        if event_times:
            tick = min(event_times)
    assert len(latencies) == 120
    return {"calculations": calculations, "joins": joins, "median_wait": median(latencies),
            "p95_wait": sorted(latencies)[113], "complete": len(latencies)}


def run():
    return [dict(seed=seed, repeat=repeat, burst=burst, coalesce=mode,
                 **evaluate(seed, repeat, burst, mode))
            for seed in range(44100, 44132)
            for repeat in (False, True) for burst in (False, True) for mode in (False, True)]


if __name__ == "__main__":
    print(json.dumps(run(), separators=(",", ":")))
