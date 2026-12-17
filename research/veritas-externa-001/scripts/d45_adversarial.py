"""DUET-045 worst cases for the hybrid: (S6) a word in M old entries followed by N-M newer
entries without it; (S7) a word in exactly CAP-1 entries spread across N. Usage
(PYTHONPATH=<tree>/src): d45_adversarial.py LABEL OUT.json N M1,M2,..."""
import itertools, json, sqlite3, statistics, sys, time
from ai_coordinator import knowledge as K
tick = itertools.count()
K._now = lambda: f"2026-12-17T00:00:00.{next(tick):012d}+00:00"
P = K.KnowledgePrincipal("ag", "agent", frozenset({"P1"}))
SH = K.KnowledgeVisibility.PROJECT_SHARED
label, outp, n, ms = sys.argv[1], sys.argv[2], int(sys.argv[3]), [int(x) for x in sys.argv[4].split(",")]
def timed(fn, reps=5):
    ts = []
    for _ in range(reps):
        t = time.perf_counter(); o = fn(); ts.append((time.perf_counter() - t) * 1e3)
    return o, round(statistics.median(ts), 2)
res = {"tree": label, "n": n, "S6_old_block": {}, "S7_spread": {}}
for m in ms:
    c = sqlite3.connect(":memory:"); c.row_factory = sqlite3.Row; kc = K.UnifiedKnowledgeCore(c)
    for i in range(m): kc.capture(P, "P1", K.KnowledgeKind.OBSERVATION, f"bloco antigo{i}", visibility=SH)
    for i in range(n - m): kc.capture(P, "P1", K.KnowledgeKind.OBSERVATION, f"outro assunto{i}", visibility=SH)
    got, t = timed(lambda: kc.find(P, query="bloco", project_id="P1", limit=20))
    ok = [e["content"] for e in got] == [f"bloco antigo{i}" for i in range(m - 1, m - 21, -1)]
    res["S6_old_block"][m] = {"ms": t, "correct": ok}
    c = sqlite3.connect(":memory:"); c.row_factory = sqlite3.Row; kc = K.UnifiedKnowledgeCore(c)
    step = n // m
    for i in range(n):
        kc.capture(P, "P1", K.KnowledgeKind.OBSERVATION, ("espalhado " if i % step == 0 else "") + f"linha{i}", visibility=SH)
    got, t = timed(lambda: kc.find(P, query="espalhado", project_id="P1", limit=20))
    res["S7_spread"][m] = {"ms": t, "n_found": len(got)}
    print(m, res["S6_old_block"][m], res["S7_spread"][m], flush=True)
open(outp, "w").write(json.dumps(res, indent=1))
