"""INTELLIGENTIA 002 - prototype: global hybrid scheduler (ordering only).

The scheduler ONLY orders the ready queue. Capacity, permissions, objectives and the
safety invariants stay with the existing governor; nothing here can change them.

Mechanisms
- Calibrated confidence: pairwise rank concordance AND relative error over a window.
- Drift detection: Page-Hinkley on the signed relative error demotes predictions at once
  (stale predictions after an environment change).
- Deterministic fallback: deadline + age (EDF with aging), never plain FIFO.
- Recovery after prediction errors: probation (k good windows) with exponential back-off
  when predictions fail repeatedly.
- Fairness / anti-starvation: any job waiting beyond a bound, or about to miss its deadline,
  enters an urgent tier ordered by deadline; predicted order also ages large jobs.
- AgentSelector: epsilon-greedy with Page-Hinkley per category and deterministic round-robin
  fallback after a detected change (as validated in INTELLIGENTIA 001 E3-B).
"""
import statistics as st


class PageHinkley:
    def __init__(self, delta=0.05, lam=2.5):
        self.delta, self.lam = delta, lam
        self.reset()

    def reset(self):
        self.s = self.m = 0.0
        self.s2 = self.m2 = 0.0

    def update(self, x):
        """Two-sided: returns True when the mean of x shifts by more than delta, cumulated beyond lam."""
        self.s += x - self.delta
        self.m = min(self.m, self.s)
        self.s2 += -x - self.delta
        self.m2 = min(self.m2, self.s2)
        if self.s - self.m > self.lam or self.s2 - self.m2 > self.lam:
            self.reset()
            return True
        return False


class Confidence:
    """Online confidence in duration predictions, with drift detection and recovery."""

    def __init__(self, n=16, on=0.75, off=0.65, mape_off=0.35, k=3, use_ph=True, backoff=True):
        self.n, self.on, self.off, self.mape_off, self.k = n, on, off, mape_off, k
        self.hist, self.trusted, self.streak = [], True, 0
        self.ph = PageHinkley() if use_ph else None
        self.backoff, self.failures, self.cooldown = backoff, 0, 0
        self.demotions = self.promotions = 0

    def _rank(self):
        pairs = [(a, b) for i, a in enumerate(self.hist) for b in self.hist[i + 1:] if a[1] != b[1]]
        if not pairs:
            return 1.0
        return sum((a[0] - b[0]) * (a[1] - b[1]) > 0 for a, b in pairs) / len(pairs)

    def _mape(self):
        return st.mean(abs(p - d) / d for p, d in self.hist)

    def demote(self):
        if self.trusted:
            self.trusted, self.streak = False, 0
            self.demotions += 1
            self.failures += 1
            self.cooldown = (2 ** min(self.failures - 1, 4)) * self.k if self.backoff else self.k

    def observe(self, pred, actual):
        if pred is None:
            return
        self.hist = (self.hist + [(pred, actual)])[-self.n:]
        if self.ph is not None and self.ph.update((pred - actual) / actual):
            self.demote()
            self.hist = self.hist[-2:]  # forget pre-change history
        if len(self.hist) < 4:
            return
        rank, mape = self._rank(), self._mape()
        if self.trusted and (rank < self.off or mape > self.mape_off):
            self.demote()
        elif not self.trusted:
            good = rank > self.on and mape < self.mape_off * 0.6
            self.streak = self.streak + 1 if good else 0
            if self.streak >= self.cooldown:
                self.trusted, self.promotions = True, self.promotions + 1
                if self.backoff and self.failures:
                    self.failures -= 0  # failures are remembered; back-off decays only via time (not modelled)


class GlobalHybridScheduler:
    def __init__(self, fairness=True, use_ph=True, backoff=True, wait_bound=24, age_div=4, rescue="feasible"):
        self.conf = Confidence(use_ph=use_ph, backoff=backoff)
        self.fairness, self.wait_bound, self.age_div, self.rescue = fairness, wait_bound, age_div, rescue
        self.used_pred = self.fallback = self.urgent = 0

    def observe(self, job):
        self.conf.observe(job.get("pred"), job["dur"])

    def key(self, j, t):
        wait = t - j["arr"]
        if self.fairness:
            latest_start = j["deadline"] - (j["pred"] if (j["pred"] is not None and self.conf.trusted) else j["dur_hint"])
            if self.rescue == "always":  # v1 (negative in E7): absolute wait bound + any late job
                urgent = wait >= self.wait_bound or t >= latest_start - 1
            else:  # v2: rescue only jobs that can STILL make it; starvation cap far above normal waits
                urgent = (latest_start - 3 <= t <= latest_start) or wait >= self.wait_bound
            if urgent:
                self.urgent += 1
                return (0, j["deadline"], j["arr"])
        if j["pred"] is not None and self.conf.trusted:
            self.used_pred += 1
            aging = wait // self.age_div if self.fairness else 0
            return (1, j["pred"] - aging, j["arr"])
        self.fallback += 1
        return (2, j["deadline"] - wait // self.age_div, j["arr"])


class AgentSelector:
    """epsilon-greedy per category + Page-Hinkley + deterministic round-robin fallback.

    Only chooses among agents already allowed for the task; never widens permissions."""

    def __init__(self, agents, categories, eps=0.1, fallback_len=12, rng=None):
        import random
        self.agents, self.eps, self.fallback_len = list(agents), eps, fallback_len
        self.stats = {(a, c): [1, 1] for a in agents for c in categories}
        self.ph = {c: PageHinkley(0.05, 3.0) for c in categories}
        self.until = {c: -1 for c in categories}
        self.rr, self.t, self.rng = 0, 0, rng or random.Random(0)
        self.changes = 0

    def choose(self, category, allowed):
        cand = [a for a in self.agents if a in allowed]
        if not cand:
            raise PermissionError("no allowed agent")
        self.t += 1
        if self.t <= self.until[category]:
            a = cand[self.rr % len(cand)]
            self.rr += 1
            return a
        if self.rng.random() < self.eps:
            return self.rng.choice(cand)
        return max(cand, key=lambda x: self.stats[(x, category)][0] / sum(self.stats[(x, category)]))

    def feedback(self, agent, category, success):
        s = self.stats[(agent, category)]
        exp = s[0] / sum(s)
        s[0 if success else 1] += 1
        if self.ph[category].update(exp - float(success)):
            for a in self.agents:
                self.stats[(a, category)] = [1, 1]
            self.until[category] = self.t + self.fallback_len
            self.changes += 1
