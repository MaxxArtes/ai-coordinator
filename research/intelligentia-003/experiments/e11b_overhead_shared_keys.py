"""E11b - shared fact keys (contradiction-heavy: 100 keys). latency of legacy / verified / observations / investigation find, 1k-20k entries.

Same workload as E9 (INTELLIGENTIA 002), more sizes and 60 queries per mode.
Uso: PYTHONPATH=<src do nucleo> python3 e11_overhead.py <rotulo> <saida.json>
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
label, path = sys.argv[1], sys.argv[2]
out = {"label": label, "sizes": {}}
for n in (1000, 5000, 20000):
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    core = UnifiedKnowledgeCore(db, source_resolver=lambda r: SHA)
    hu = KnowledgePrincipal("h", "human", frozenset({"P1"}))
    sup = KnowledgePrincipal("s", "supervisor", frozenset({"P1"}))
    ag = KnowledgePrincipal("a", "agent", frozenset({"P1"}))
    for i in range(n):
        e = core.capture(ag, "P1", KnowledgeKind.OBSERVATION, f"simbolo{i % 50} valor {i} modulo m{i % 7}",
                         visibility=KnowledgeVisibility.PROJECT_SHARED)
        core.declare_fact(ag, e["id"], fact_kind="constant", fact_key=f"m.k{i % 100}", value=str(i))
        if i % 10 == 0:
            core.transition(hu, e["id"], expected_revision=1, new_state="proposed", reason="r",
                            new_evidence_level=KnowledgeEvidenceLevel.HUMAN_REVIEWED)
            core.bind_source(sup, e["id"], source_ref=f"f{i % 7}.py", source_sha256=SHA)
    res = {}
    for mode in ("legacy", "verified", "observations", "investigation"):
        ts = []
        for q in range(60):
            t0 = time.perf_counter()
            if mode == "legacy":
                core.find(ag, query=f"simbolo{q % 50}", project_id="P1", trust=KnowledgeTrust.LEGACY)
            elif mode == "verified":
                core.find_trusted(ag, query=f"simbolo{q % 50}", project_id="P1")
            elif mode == "observations":
                core.find_observations(ag, query=f"simbolo{q % 50}", project_id="P1")
            else:
                core.find(ag, query=f"simbolo{q % 50}", project_id="P1", trust=KnowledgeTrust.INVESTIGATION)
            ts.append((time.perf_counter() - t0) * 1000)
        ts.sort()
        res[mode] = {"p50_ms": round(st.median(ts), 3), "p95_ms": round(ts[int(0.95 * len(ts)) - 1], 3)}
    for mode in ("verified", "observations", "investigation"):
        res[mode]["ratio_p50_vs_legacy"] = round(res[mode]["p50_ms"] / res["legacy"]["p50_ms"], 2)
    out["sizes"][n] = res
    print(label, n, {k: (v["p50_ms"], v.get("ratio_p50_vs_legacy")) for k, v in res.items()}, flush=True)
json.dump(out, open(path, "w"), indent=1)
