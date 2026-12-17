"""Custo de find_trusted por texto com N entradas não verificadas + 1 confiável (antiga). 30 repetições, ms."""
import hashlib, itertools, json, sqlite3, statistics, sys, time
from ai_coordinator.knowledge import KnowledgeKind, KnowledgePrincipal, KnowledgeTrust, KnowledgeVisibility, UnifiedKnowledgeCore
SUP = KnowledgePrincipal("sup", "supervisor", frozenset({"P1"})); AG = KnowledgePrincipal("ag", "agent", frozenset({"P1"}))
H = lambda s: hashlib.sha256(s.encode()).hexdigest()
out = {}
for n in (0, 1000, 10000):
    tick = itertools.count(); c = sqlite3.connect(":memory:"); c.row_factory = sqlite3.Row
    kc = UnifiedKnowledgeCore(c, default_trust=KnowledgeTrust.VERIFIED, source_resolver=lambda r: H("v1"),
                              clock=lambda: "2026-12-17T%02d:%02d:%02d.%06dZ" % ((m := next(tick)) // 3600000 % 24, m // 60000 % 60, m // 1000 % 60, m % 1000000))
    e = kc.capture(AG, "P1", KnowledgeKind.OBSERVATION, "porta do servidor de testes 8080", visibility=KnowledgeVisibility.PROJECT_SHARED)
    kc.db.execute("UPDATE knowledge_entries SET evidence_level='human_reviewed', nature='validated_finding' WHERE id=?", (e["id"],)); kc.db.commit()
    kc.bind_source(SUP, e["id"], source_ref="src/net.py", source_sha256=H("v1"))
    for j in range(n): kc.capture(AG, "P1", KnowledgeKind.OBSERVATION, f"porta do servidor de testes nota {j}", visibility=KnowledgeVisibility.PROJECT_SHARED)
    ts = []
    for _ in range(30):
        t = time.perf_counter(); r = kc.find_trusted(SUP, query="porta servidor testes", project_id="P1"); ts.append((time.perf_counter() - t) * 1000)
    out[n] = {"p50_ms": round(statistics.median(ts), 2), "status": r["status"]}
print(json.dumps(out)); json.dump(out, open(sys.argv[1], "w"))
