# Copia literal do modulo da PROBATIO 002 (patches/A-adaptive.patch sha256 082d4ea9...7d9c), so para simulacao.
"""ADAPTATIO 002 - governed EDF dispatcher (prototype, research only, dependency-free).

Implements the GOVERNANTIA 002 recommendation (EDF + aging 0.5, local CPU guard,
per-project calibration, implausible-deadline defence, fair-share penalty) as a small
library, plus what the simulation did not have:

  * deterministic fallback: an estimate that is missing, NaN, infinite, <= 0, absurdly
    large, or a predictor that raises, never reaches the ordering. The task is ordered by
    plain EDF + aging on its raw deadline (the DISTRIBUTIO 001 behaviour), and the event is
    recorded. Same inputs -> same order (ties broken by task id, never by dict/hash order).
  * calibration is clamped (ratio in [0.25, 4]) so one lying project cannot poison its own
    or anyone's ordering without bound; drift above 20% emits a ``needs_review`` event.
  * starvation guard for the CPU lock: if nothing local is running, the head task is always
    dispatched, whatever its weight. ADAPTATIO 002 found that this alone is NOT enough: a
    steady stream of light tasks keeps the CPU from ever being empty, and a heavy task then
    waits forever (test_starvation_*). Fix: head-of-line reservation - once the first task
    in EDF order is blocked by the guard and has waited ``reserve_after``, nothing behind it
    starts locally until the load drains.
  * hard budget invariant: ``fits_budget`` never admits a task whose believed cost passes
    the remaining budget; the caller must still preempt on overrun (see tests).

Nothing here is wired into src/. The integration patch adds this file as an isolated
module behind a flag that is off by default.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Iterable, Optional

FULL = frozenset({"cpu", "calib", "share"})
MAX_EST = 1e7          # estimates above this are treated as invalid (overflow / garbage)
RATIO_MIN, RATIO_MAX = 0.25, 4.0


@dataclass
class Task:
    id: int
    project: str
    arrival: float
    deadline: float
    est: Optional[float] = None       # declared / predicted work, same unit as time
    meta: dict = field(default_factory=dict)


def _valid(x) -> bool:
    try:
        return x is not None and isinstance(x, (int, float)) and math.isfinite(x) and 0 < x <= MAX_EST
    except Exception:
        return False


class Dispatcher:
    def __init__(self, cpu_capacity: float = 4, aging: Optional[float] = 0.5, components: Iterable[str] = FULL,
                 big_threshold: float = 40, ewma: float = 0.3, slack_mult: float = 2.0,
                 slack_add: float = 60, share_penalty: float = 400,
                 predictor: Optional[Callable[[Task], float]] = None, fallback_est: float = 10.0,
                 reserve_after: Optional[float] = 1000):
        self.cap = cpu_capacity
        self.aging = aging
        self.comps = frozenset(components)
        self.big = big_threshold
        self.ewma = ewma
        self.slack_mult, self.slack_add, self.share_penalty = slack_mult, slack_add, share_penalty
        self.predictor = predictor
        self.fallback_est = fallback_est
        self.reserve_after = reserve_after  # head-of-line reservation for CPU-blocked heavy tasks
        self.ratio: dict[str, float] = {}
        self.usage: dict[str, float] = {}
        self.projects: set[str] = set()
        self.events: list[tuple] = []

    # ---------- estimates ----------
    def raw_estimate(self, t: Task) -> tuple[float, bool]:
        """(estimate, fallback_used). Never raises."""
        est = t.est
        if self.predictor is not None:
            try:
                est = self.predictor(t)
            except Exception as e:  # predictor failure must not stop dispatch
                self._event("predictor_error", t.id, type(e).__name__)
                est = None
        if _valid(est):
            return float(est), False
        self._event("fallback", t.id, repr(est))
        return self.fallback_est, True

    def calibrated(self, t: Task) -> tuple[float, bool]:
        est, fb = self.raw_estimate(t)
        if fb or "calib" not in self.comps:
            return est, fb
        return est * self.ratio.get(t.project, 1.0), False

    def weight(self, t: Task) -> int:
        est, _ = self.calibrated(t)
        return 2 if est >= self.big else 1

    # ---------- ordering ----------
    def key(self, t: Task, now: float) -> tuple:
        self.projects.add(t.project)
        if self.aging is None:  # FIFO
            return (t.arrival, t.id)
        est, fb = self.calibrated(t)
        dl = t.deadline
        if "share" in self.comps and not fb:
            floor = t.arrival + self.slack_mult * est + self.slack_add
            if dl < floor:
                dl = floor  # an implausibly tight deadline is not believed
            tot = sum(self.usage.values()) or 1.0
            over = self.usage.get(t.project, 0.0) / tot - 2.0 / max(1, len(self.projects))
            dl += self.share_penalty * max(0.0, over)
        return (dl - self.aging * (now - t.arrival), t.arrival, t.id)

    def order(self, queue: list[Task], now: float) -> list[Task]:
        return sorted(queue, key=lambda t: self.key(t, now))

    def pick_local(self, queue: list[Task], now: float, local_load: float) -> Optional[Task]:
        """Next task for a free local slot, honouring the CPU guard. local_load = sum of
        weights of local tasks running now."""
        for t in self.order(queue, now):
            if "cpu" in self.comps and local_load > 0 and local_load + self.weight(t) > self.cap:
                if self.reserve_after is not None and now - t.arrival >= self.reserve_after:
                    # A task that is first in line, blocked only by the CPU guard and old enough,
                    # reserves the CPU: nothing behind it starts locally until load drains.
                    self._event("reserve", t.id, round(now - t.arrival, 1))
                    return None
                continue
            return t
        return None

    @staticmethod
    def fits_budget(spent: float, cost_per_unit: float, believed_units: float, budget: Optional[float]) -> bool:
        if budget is None:
            return True
        if not (_valid(believed_units) and math.isfinite(cost_per_unit) and cost_per_unit >= 0):
            return False  # unknown size on a budgeted agent: fail closed
        return spent + cost_per_unit * believed_units <= budget

    # ---------- feedback ----------
    def observe(self, t: Task, actual: float, used: Optional[float] = None) -> None:
        self.usage[t.project] = self.usage.get(t.project, 0.0) + (actual if used is None else used)
        est, fb = self.raw_estimate(t)
        if fb or not _valid(actual):
            return
        r = actual / est
        old = self.ratio.get(t.project, 1.0)
        new = min(RATIO_MAX, max(RATIO_MIN, (1 - self.ewma) * old + self.ewma * r))
        self.ratio[t.project] = new
        if abs(new - 1.0) > 0.20:
            self._event("needs_review", t.project, round(new, 3))

    # ---------- persistence (for restart after crash) ----------
    def state(self) -> dict:
        return {"ratio": dict(self.ratio), "usage": dict(self.usage), "projects": sorted(self.projects)}

    def load_state(self, s: dict) -> None:
        self.ratio = {k: min(RATIO_MAX, max(RATIO_MIN, float(v))) for k, v in s.get("ratio", {}).items()
                      if math.isfinite(float(v)) and float(v) > 0}
        self.usage = {k: float(v) for k, v in s.get("usage", {}).items() if math.isfinite(float(v)) and float(v) >= 0}
        self.projects = set(s.get("projects", []))

    def _event(self, kind, ref, detail):
        if len(self.events) < 100000:
            self.events.append((kind, ref, detail))


def make_dispatcher(policy: str, **kw) -> Dispatcher:
    """Flag mapping. 'edf_a05' is the rollback target (DISTRIBUTIO 001 behaviour)."""
    if policy == "fifo":
        return Dispatcher(aging=None, components=(), **kw)  # arrival order
    if policy == "edf_a05":
        return Dispatcher(components=(), **kw)
    if policy == "gov_cpu_only":
        return Dispatcher(components=("cpu",), **kw)
    if policy == "gov_rec":
        return Dispatcher(components=FULL, **kw)
    raise ValueError(f"unknown policy {policy!r}")


ENV_FLAG = "AI_COORDINATOR_SCHEDULER"
ALLOWED = ("off", "fifo", "edf_a05", "gov_cpu_only", "gov_rec")


def policy_from_env(environ=None) -> Optional[str]:
    """Flag, OFF by default. Returns None (no new behaviour) unless the operator sets
    AI_COORDINATOR_SCHEDULER to one of ALLOWED. Unknown values fail closed to None."""
    import os
    v = (environ if environ is not None else os.environ).get(ENV_FLAG, "off").strip().lower()
    return None if v not in ALLOWED or v == "off" else v
