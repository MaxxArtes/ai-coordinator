# Variante para árvores com I1-verified (PROBATIO 002): o núcleo nasce com default_trust=LEGACY, o caminho que P-M39/P-M45 mudam. Gerada de test_pm39_find_window.py em DUET-054.
"""P-M39: busca por texto sem janela fixa de 1.000 e empates mais novos primeiro.
Rodar com PYTHONPATH=<arvore>/src. Na main, os testes de comportamento falham (controle negativo)."""
import itertools, sqlite3
import pytest
from ai_coordinator import knowledge as K

@pytest.fixture
def kc(monkeypatch):
    tick = itertools.count()
    monkeypatch.setattr(K, "_now", lambda: f"2026-12-17T00:00:00.{next(tick):012d}+00:00")
    c = sqlite3.connect(":memory:"); c.row_factory = sqlite3.Row
    return K.UnifiedKnowledgeCore(c, default_trust=K.KnowledgeTrust.LEGACY)

P = K.KnowledgePrincipal("ag", "agent", frozenset({"P1"}))
OTHER = K.KnowledgePrincipal("intruso", "agent", frozenset({"P1"}))

def cap(kc, text, who=P, tags=(), context=None):
    return kc.capture(who, "P1", K.KnowledgeKind.OBSERVATION, text,
                      visibility=K.KnowledgeVisibility.PROJECT_SHARED, tags=list(tags), context=context or {})

def test_old_entry_survives_flood_by_other_agent(kc):
    cap(kc, "decisao sobre backup noturno")
    for j in range(1100):
        cap(kc, f"ruido {j}", who=OTHER)
    got = kc.find(P, query="backup", project_id="P1")
    assert [e["content"] for e in got] == ["decisao sobre backup noturno"]

def test_tag_only_match_beyond_window(kc):
    cap(kc, "sem palavra", tags=["etiquetaunica"])
    for j in range(1050):
        cap(kc, f"ruido {j}")
    assert len(kc.find(P, query="etiquetaunica", project_id="P1")) == 1

def test_ties_return_newest_first(kc):
    for v in range(30):
        cap(kc, f"k1 vale v{v}")
    got = kc.find(P, query="k1", project_id="P1", limit=5)
    assert [e["content"] for e in got] == [f"k1 vale v{v}" for v in (29, 28, 27, 26, 25)]

def test_empty_query_returns_newest(kc):
    for v in range(40):
        cap(kc, f"item {v}")
    got = kc.find(P, query="", project_id="P1", limit=3)
    assert [e["content"] for e in got] == ["item 39", "item 38", "item 37"]

def test_higher_relevance_still_wins_over_newer(kc):
    cap(kc, "alfa beta")
    for j in range(200):
        cap(kc, f"alfa {j}")
    got = kc.find(P, query="alfa beta", project_id="P1", limit=1)
    assert got[0]["content"] == "alfa beta"

def test_context_mismatch_still_excluded_across_pages(kc):
    cap(kc, "porta 8080 liberada", context={"env": "prod"})
    cap(kc, "porta 8080 liberada staging", context={"env": "staging"})
    for j in range(1200):
        cap(kc, f"ruido {j}")
    got = kc.find(P, query="porta", project_id="P1", context={"env": "prod"})
    assert [e["content"] for e in got] == ["porta 8080 liberada"]

def test_unicode_casefold_match(kc):
    cap(kc, "Configuração da AÇÃO crítica")
    for j in range(1100):
        cap(kc, f"ruido {j}")
    assert len(kc.find(P, query="ação", project_id="P1")) == 1

def test_partial_newer_matches_do_not_stop_scan(kc):
    cap(kc, "senha rotacionada")
    for j in range(5):
        cap(kc, f"senha antiga {j}")
    got = kc.find(P, query="senha rotacionada", project_id="P1", limit=1)
    assert got[0]["content"] == "senha rotacionada"

def test_recent_index_serves_newest_first_scan(kc):
    plan = kc.db.execute(
        "EXPLAIN QUERY PLAN SELECT * FROM knowledge_entries WHERE project_id = ? ORDER BY created_at DESC, id DESC LIMIT 50", ["P1"]
    ).fetchall()
    detail = " ".join(str(tuple(r)) for r in plan)
    assert "idx_knowledge_recent" in detail and "TEMP B-TREE" not in detail
