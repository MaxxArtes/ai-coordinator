"""Synthetic notification and review queue with one decision per required item."""
import gzip
import json
from math import ceil
from pathlib import Path
import random


MODES = ("individual", "grouped", "priority", "progressive")
AVAILABILITY = ("steady", "limited", "intermittent")
DETAIL_MODELS = ("neutral", "saving", "reopen_penalty")
CRITICAL_LOADS = (.10, .40)
TICKS = 400


def arrivals(seed, probability):
    rng = random.Random(seed)
    return [(key, key // 4 + (key // 40) * 8, rng.random() < probability,
             rng.random() < .28, rng.randint(1, 4)) for key in range(140)]


def can_review(tick, availability):
    if availability == "intermittent":
        return tick % 24 < 10
    return availability == "steady" or tick % 3 == 0


def duration(job, mode, detail_model):
    _, _, _, complex_case, base = job
    if mode != "progressive":
        return base + 1
    if detail_model == "saving" and not complex_case:
        return base
    if detail_model == "reopen_penalty" and complex_case:
        return base + 4
    return base + 1


def p95(values):
    return sorted(values)[ceil(len(values) * .95) - 1] if values else None


def simulate(seed, probability, availability, mode, detail_model):
    jobs = arrivals(seed, probability)
    due = {}
    for job in jobs:
        due.setdefault(job[1], []).append(job)
    waiting, approved, delays = [], set(), []
    reviewing, grouped = None, 0
    alerts, critical_alerts, peak = 0, 0, 0
    for tick in range(TICKS):
        for job in due.get(tick, []):
            waiting.append(job)
            if job[2] or mode == "individual":
                alerts += 1
                critical_alerts += job[2]
            else:
                grouped += 1
        if grouped and (tick % 6 == 5 or tick == TICKS - 1):
            alerts += 1
            grouped = 0
        if reviewing and reviewing[1] == tick:
            job = reviewing[0]
            assert job[0] not in approved
            approved.add(job[0])
            delays.append((job[2], tick - job[1]))
            reviewing = None
        if not reviewing and waiting and can_review(tick, availability):
            candidates = range(len(waiting))
            if mode in ("priority", "progressive"):
                rank = min(candidates, key=lambda i: (
                    not waiting[i][2] and tick - waiting[i][1] < 25,
                    waiting[i][1], waiting[i][0],
                ))
            else:
                rank = 0
            job = waiting.pop(rank)
            reviewing = (job, tick + duration(job, mode, detail_model))
        peak = max(peak, len(waiting) + bool(reviewing))
    assert len(approved) + len(waiting) + bool(reviewing) == len(jobs)
    critical = [age for is_critical, age in delays if is_critical]
    assert critical_alerts == sum(job[2] for job in jobs)
    return dict(seed=seed, critical_load=probability, availability=availability, mode=mode,
                details=detail_model, approved=len(approved), critical_approved=len(critical),
                critical_p95=p95(critical), total_p95=p95([age for _, age in delays]),
                alerts=alerts, critical_alerts=critical_alerts, backlog=len(jobs)-len(approved),
                peak_backlog=peak)


def run():
    return [simulate(seed, probability, availability, mode, details)
            for seed in range(48400, 48432) for probability in CRITICAL_LOADS
            for availability in AVAILABILITY for mode in MODES for details in DETAIL_MODELS
            if details == "neutral" or mode == "progressive"]


if __name__ == "__main__":
    out = Path("data/cp5")
    out.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(run(), separators=(",", ":")).encode()
    (out / "supervision.json.gz").write_bytes(gzip.compress(payload, mtime=0))
