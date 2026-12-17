"""DUET-086: custo de reviewed_precedents com muitos experimentos revisados.
Uso: python3 -I e86c_cost.py <raiz>  -> JSON por linha (ms, mediana de 7)."""
import json
import sqlite3
import statistics
import sys
import time

root = sys.argv[1]
sys.path.insert(0, root + "/src")
from ai_coordinator.knowledge import KnowledgePrincipal, UnifiedKnowledgeCore  # noqa: E402
from ai_coordinator.knowledge_learning import KnowledgeLearning  # noqa: E402

P = "p"
H = KnowledgePrincipal("h", "human", {P})
A = KnowledgePrincipal("a", "agent", {P})
for n_rev, n_sem in ((10, 0), (500, 0), (3000, 0), (10, 3000)):
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    kl = KnowledgeLearning(UnifiedKnowledgeCore(db))
    for i in range(n_rev):
        e = kl.propose_experiment(H, P, f"cache redis variante {i} timeout", "a", "b")
        o = kl.record_observation(A, e["id"], outcome="success", summary="ok", evidence_refs=["r"])
        kl.review_observation(H, e["id"], observation_id=o, decision="accepted", reason="ok")
    for i in range(n_sem):
        kl.propose_experiment(A, P, f"fila kafka variante {i}", "a", "b")
    ts = []
    for _ in range(7):
        t = time.perf_counter()
        kl.reviewed_precedents(H, query="cache redis timeout")
        ts.append((time.perf_counter() - t) * 1000)
    print(json.dumps({"arvore": root.rstrip("/").split("/")[-1], "revisados": n_rev,
                      "sem_revisao": n_sem, "ms": round(statistics.median(ts), 2)}))
