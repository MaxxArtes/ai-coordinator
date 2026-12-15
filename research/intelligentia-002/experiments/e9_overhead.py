"""E9 - Computational overhead of verified retrieval vs legacy find() on the patched core.
Uso: PYTHONPATH=<patched src> python3 e9_overhead.py <saida.json>
"""
import hashlib
import json
import sqlite3
import statistics as st
import sys
import time

from ai_coordinator.knowledge import (KnowledgeEvidenceLevel, KnowledgeKind, KnowledgePrincipal, KnowledgeTrust,
                                      KnowledgeVisibility, UnifiedKnowledgeCore)

SHA = hashlib.sha256(b"v1").hexdigest()
out = {}
for n in (1000, 5000):
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    core = UnifiedKnowledgeCore(db, source_resolver=lambda r: SHA)
    hu = KnowledgePrincipal("h", "human", frozenset({"P1"}))
    sup = KnowledgePrincipal("s", "supervisor", frozenset({"P1"}))
    ag = KnowledgePrincipal("a", "agent", frozenset({"P1"}))
    for i in range(n):
        e = core.capture(ag, "P1", KnowledgeKind.OBSERVATION, f"simbolo{i % 50} valor {i} modulo m{i % 7}",
                         visibility=KnowledgeVisibility.PROJECT_SHARED)
        core.declare_fact(ag, e["id"], fact_kind="constant", fact_key=f"m.k{i}", value=str(i))
        if i % 10 == 0:
            core.transition(hu, e["id"], expected_revision=1, new_state="proposed", reason="r",
                            new_evidence_level=KnowledgeEvidenceLevel.HUMAN_REVIEWED)
            core.bind_source(sup, e["id"], source_ref=f"f{i % 7}.py", source_sha256=SHA)
    res = {}
    for mode in ("legacy", "verified", "observations"):
        ts = []
        for q in range(30):
            t0 = time.perf_counter()
            if mode == "legacy":
                core.find(ag, query=f"simbolo{q % 50}", project_id="P1", trust=KnowledgeTrust.LEGACY)
            elif mode == "verified":
                core.find_trusted(ag, query=f"simbolo{q % 50}", project_id="P1")
            else:
                core.find_observations(ag, query=f"simbolo{q % 50}", project_id="P1")
            ts.append((time.perf_counter() - t0) * 1000)
        res[mode] = {"p50_ms": round(st.median(ts), 3), "p95_ms": round(sorted(ts)[int(0.95 * len(ts)) - 1], 3)}
    out[n] = res
    print(n, res)
json.dump(out, open(sys.argv[1], "w"), indent=1)
