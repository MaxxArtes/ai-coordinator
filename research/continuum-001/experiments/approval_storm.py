"""Offline queue experiment. Results are reviewer completions, never grants."""
import argparse
from collections import deque
from dataclasses import dataclass
import json
import random
from statistics import median


@dataclass(frozen=True)
class Request:
    agent: str
    mission: str
    revision: int
    operation: str
    deterministic_failure: bool = False


POLICIES = {
    "control": (False, None, False),
    "dedup": (True, None, False),
    "cap": (False, 8, False),
    "filter": (False, None, True),
    "combined": (True, 8, True),
}
SCENARIOS = ("duplicates", "distinct", "deterministic", "legitimate")


def workload(seed, scenario):
    rng = random.Random(seed)
    events = []
    for tick in range(40):
        requests = [
            Request("agent", "mission", 2, f"legitimate-{tick}")
        ] if rng.random() < 0.55 else []
        if 10 <= tick < 23 and scenario != "legitimate":
            for i in range(rng.randrange(5, 10)):
                requests.append(Request(
                    "burst", "mission", 2,
                    f"operation-{tick}-{i}" if scenario == "distinct" else "operation",
                    scenario == "deterministic",
                ))
        events.append(requests)
    return events


def evaluate(events, policy):
    dedup, cap, filtering = POLICIES[policy]
    queue = deque()
    unique_legitimate = set()
    counters = dict(offered=0, peak=0, deferred=0, filtered=0, merged=0, reviewed=0)
    for tick in range(100):
        for request in events[tick] if tick < len(events) else ():
            counters["offered"] += 1
            if filtering and request.deterministic_failure:
                counters["filtered"] += 1
            elif dedup and request in queue:
                counters["merged"] += 1
            elif cap is not None and len(queue) >= cap:
                counters["deferred"] += 1
            else:
                queue.append(request)
        counters["peak"] = max(counters["peak"], len(queue))
        for _ in range(min(2, len(queue))):
            item = queue.popleft()
            counters["reviewed"] += 1
            if not item.deterministic_failure:
                unique_legitimate.add(item)
    counters["pending"] = len(queue)
    counters["legitimate_scopes_reviewed"] = len(unique_legitimate)
    return counters


def run():
    rows = []
    for scenario in SCENARIOS:
        for seed in range(42000, 42032):
            events = workload(seed, scenario)
            for policy in POLICIES:
                rows.append(dict(scenario=scenario, seed=seed, policy=policy,
                                 **evaluate(events, policy)))
    summary = []
    for scenario in SCENARIOS:
        for policy in POLICIES:
            group = [row for row in rows if row["scenario"] == scenario and row["policy"] == policy]
            summary.append(dict(scenario=scenario, policy=policy, **{
                key: median(row[key] for row in group)
                for key in ("peak", "reviewed", "deferred", "filtered", "merged", "legitimate_scopes_reviewed")
            }))
    return {"rows": rows, "summary": summary}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", action="store_true")
    args = parser.parse_args()
    result = run()
    print(json.dumps(result["summary"] if args.summary else result, indent=2))
