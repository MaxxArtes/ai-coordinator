"""INTELLIGENTIA 003 - prototype: where the scheduler gets a job's size class.

The global hybrid scheduler (INTELLIGENTIA 002) uses a size hint only to decide when a job
must be rescued (latest feasible start). Three sources, combined in a fixed order:

1. DECLARED  - the submitter says small/big. Optional, never required.
2. ESTIMATED - the Coordinator learns per task category from completed jobs (observed
               durations, never the submitter's claim). Cold categories return None.
3. UNKNOWN   - deterministic fallback: a fixed mid hint. No guessing, no learning.

``ValidatedResolver`` (policy H) trusts a declaration only while that submitter's past
declarations matched the observed outcome; a source that inflates its class to jump the
queue loses its say and falls back to the estimate, then to the fixed hint.
The resolver only produces a number for ordering; it cannot change capacity, permissions,
deadlines or objectives.
"""
import statistics as st

SMALL_HINT, BIG_HINT, UNKNOWN_HINT = 3, 13, 8
BIG_THRESHOLD = 8  # observed duration >= this counts as "big"


class CategoryEstimator:
    """Online per-category estimate from OBSERVED durations; cold start -> None."""

    def __init__(self, min_samples=3, window=12):
        self.min_samples, self.window = min_samples, window
        self.obs = {}

    def observe(self, category, duration):
        self.obs[category] = (self.obs.get(category, []) + [duration])[-self.window:]

    def estimate(self, category):
        xs = self.obs.get(category)
        if not xs or len(xs) < self.min_samples:
            return None
        return "big" if st.median(xs) >= BIG_THRESHOLD else "small"


class Reliability:
    """Per-submitter agreement between declared class and observed class (Beta(1,1) prior)."""

    def __init__(self, threshold=0.7, min_samples=4):
        self.threshold, self.min_samples = threshold, min_samples
        self.stats = {}

    def observe(self, submitter, declared, duration):
        if declared is None:
            return
        ok, bad = self.stats.get(submitter, (1, 1))
        hit = (declared == "big") == (duration >= BIG_THRESHOLD)
        self.stats[submitter] = (ok + hit, bad + (not hit))

    def trusted(self, submitter):
        ok, bad = self.stats.get(submitter, (1, 1))
        if ok + bad - 2 < self.min_samples:
            return True  # benefit of the doubt until there is evidence
        return ok / (ok + bad) >= self.threshold


def hint(cls):
    return {"small": SMALL_HINT, "big": BIG_HINT}.get(cls, UNKNOWN_HINT)


class Resolver:
    """mode: declared | estimated | unknown | unknown_big | validated | oracle."""

    def __init__(self, mode):
        self.mode = mode
        self.est = CategoryEstimator()
        self.rel = Reliability()
        self.used = {"declared": 0, "estimated": 0, "unknown": 0, "oracle": 0}

    def observe(self, job):
        self.est.observe(job["category"], job["dur"])
        self.rel.observe(job["submitter"], job.get("declared"), job["dur"])

    def resolve(self, job):
        m = self.mode
        if m == "oracle":
            self.used["oracle"] += 1
            return "big" if job["big"] else "small"
        if m == "declared":
            if job.get("declared") is not None:
                self.used["declared"] += 1
                return job["declared"]
            self.used["unknown"] += 1
            return None
        if m == "estimated":
            e = self.est.estimate(job["category"])
            self.used["estimated" if e else "unknown"] += 1
            return e
        if m in ("unknown", "unknown_big"):
            self.used["unknown"] += 1
            return None if m == "unknown" else "big"
        # validated (H): declaration if its source is reliable, else estimate, else unknown
        d = job.get("declared")
        if d is not None and self.rel.trusted(job["submitter"]):
            self.used["declared"] += 1
            return d
        e = self.est.estimate(job["category"])
        self.used["estimated" if e else "unknown"] += 1
        return e
