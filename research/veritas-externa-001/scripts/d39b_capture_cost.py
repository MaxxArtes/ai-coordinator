"""DUET-039 · custo de escrita do índice idx_knowledge_recent: N capturas, média em µs. Uso: PYTHONPATH=<arvore>/src ... N"""
import itertools, sqlite3, sys, time, json
from ai_coordinator import knowledge as K
tick = itertools.count(); K._now = lambda: f"2026-12-17T00:00:00.{next(tick):012d}+00:00"
P = K.KnowledgePrincipal("ag", "agent", frozenset({"P1"}))
c = sqlite3.connect(":memory:"); c.row_factory = sqlite3.Row; kc = K.UnifiedKnowledgeCore(c)
n = int(sys.argv[1]); t = time.perf_counter()
for i in range(n): kc.capture(P, "P1", K.KnowledgeKind.OBSERVATION, f"assunto z{i}", visibility=K.KnowledgeVisibility.PROJECT_SHARED)
print(json.dumps({"n": n, "us": round((time.perf_counter() - t) / n * 1e6, 2)}))
