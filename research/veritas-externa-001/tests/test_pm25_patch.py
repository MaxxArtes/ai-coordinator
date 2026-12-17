"""P-M25 aplicado em knowledge.py (find_trusted real). Rodar com PYTHONPATH=<main+I1+I2+P-M25>/src.
Na árvore sem P-M25 estes testes devem falhar (controle negativo)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import m25c_retrieval_window as w

def test_conflict_not_hidden_by_old_versions():
    for n in (99, 100, 300):
        assert w.run(n, fixed=False)["W1"]["status"] == "conflict", n

def test_current_version_not_hidden_by_stale_versions():
    for n in (99, 100, 300):
        assert w.run(n, fixed=False)["W2"]["values"] == ["B"], n

def test_fact_not_forgotten_after_flood_of_unrelated_entries():
    assert w.run(1200, fixed=False)["W3"]["values"] == ["B"]

def test_newest_trusted_version_first():
    kc, src = w.core(); src["attest/k"] = w.H("att")
    for _ in range(30): w.put(kc, "k9", "A", "attest/k", w.H("att"))
    r = kc.find_trusted(w.SUP, query="k9", project_id="P1", fact_kind="constant", fact_key="k9", limit=5)
    assert r["status"] == "known" and len(r["entries"]) == 5
    assert [e["created_at"] for e in r["entries"]] == sorted((e["created_at"] for e in r["entries"]), reverse=True)

def test_other_project_versions_not_visible():
    kc, src = w.core(); src["attest/k"] = w.H("att")
    w.put(kc, "k1", "A", "attest/k", w.H("att"))
    other = w.KnowledgePrincipal("x", "supervisor", frozenset({"P2"}))
    r = kc.find_trusted(other, query="k1", project_id="P1", fact_kind="constant", fact_key="k1")
    assert r["status"] == "unknown"

def test_old_conflicting_version_beyond_100_newer_ones_still_conflicts():
    # an old trusted A followed by 150 newer trusted B: both are trusted, so the answer is "conflict",
    # never "known B" (a cap on versions of the key would hide the contradiction)
    kc, src = w.core(); src["attest/k"] = w.H("att")
    w.put(kc, "k1", "A", "attest/k", w.H("att"))
    for _ in range(150): w.put(kc, "k1", "B", "attest/k", w.H("att"))
    assert kc.find_trusted(w.SUP, query="k1", project_id="P1", fact_kind="constant", fact_key="k1")["status"] == "conflict"

def test_context_mismatch_excluded():
    kc, src = w.core(); src["attest/k"] = w.H("att")
    for env, val in (("prod", "A"), ("dev", "B")):
        e = kc.capture(w.AG, "P1", w.KnowledgeKind.OBSERVATION, f"k1 vale {val}", visibility=w.KnowledgeVisibility.PROJECT_SHARED,
                       context={"env": env})
        kc.declare_fact(w.AG, e["id"], fact_kind="constant", fact_key="k1", value=val)
        kc.db.execute("UPDATE knowledge_entries SET evidence_level='human_reviewed', nature='validated_finding' WHERE id=?", (e["id"],)); kc.db.commit()
        kc.bind_source(w.SUP, e["id"], source_ref="attest/k", source_sha256=w.H("att"))
    r = kc.find_trusted(w.SUP, query="k1", project_id="P1", fact_kind="constant", fact_key="k1", context={"env": "prod"})
    assert r["status"] == "known" and w.vals(r) == ["A"], (r["status"], w.vals(r))
