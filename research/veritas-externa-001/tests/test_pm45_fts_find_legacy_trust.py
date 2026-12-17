# Variante para árvores com I1-verified (PROBATIO 002): o núcleo nasce com default_trust=LEGACY, o caminho que P-M39/P-M45 mudam. Gerada de test_pm45_fts_find.py em DUET-054.
"""P-M45 (protótipo): índice de texto completo para knowledge.find.
Rodar com PYTHONPATH=<arvore>/src. Na árvore sem o índice (mki), os testes que dependem
do índice são pulados; os de comportamento passam nas duas (o índice só escolhe candidatos)."""
import itertools, sqlite3
import pytest
from ai_coordinator import knowledge as K

HAS_FTS = hasattr(K, "_FTS_RARE_CAP")
needs_fts = pytest.mark.skipif(not HAS_FTS, reason="árvore sem P-M45")

@pytest.fixture
def kc(monkeypatch):
    tick = itertools.count()
    monkeypatch.setattr(K, "_now", lambda: f"2026-12-17T00:00:00.{next(tick):012d}+00:00")
    c = sqlite3.connect(":memory:"); c.row_factory = sqlite3.Row
    return K.UnifiedKnowledgeCore(c, default_trust=K.KnowledgeTrust.LEGACY)

P = K.KnowledgePrincipal("ag", "agent", frozenset({"P1"}))
P2 = K.KnowledgePrincipal("ag2", "agent", frozenset({"P2"}))

def cap(kc, text, tags=(), project="P1", who=P, vis=K.KnowledgeVisibility.PROJECT_SHARED):
    return kc.capture(who, project, K.KnowledgeKind.OBSERVATION, text, visibility=vis, tags=list(tags))

def contents(got):
    return [e["content"] for e in got]

def test_rare_word_deep_in_history(kc):
    cap(kc, "rotacao da chave mestra")
    for j in range(3000):
        cap(kc, f"ruido {j}")
    assert contents(kc.find(P, query="mestra", project_id="P1")) == ["rotacao da chave mestra"]

def test_tag_only_rare(kc):
    cap(kc, "sem palavra", tags=["etiquetarara"])
    for j in range(500):
        cap(kc, f"ruido {j}")
    assert contents(kc.find(P, query="etiquetarara", project_id="P1")) == ["sem palavra"]

def test_underscore_is_part_of_word(kc):
    cap(kc, "falha_critica no deploy")
    cap(kc, "falha simples")
    assert contents(kc.find(P, query="falha_critica", project_id="P1")) == ["falha_critica no deploy"]
    assert contents(kc.find(P, query="falha", project_id="P1")) == ["falha simples"]

def test_case_insensitive_ascii(kc):
    cap(kc, "Deploy NOTURNO")
    assert len(kc.find(P, query="deploy noturno", project_id="P1")) == 1

def test_non_ascii_query_still_found(kc):
    cap(kc, "Straße fechada")
    cap(kc, "CAFÉ pronto")
    assert contents(kc.find(P, query="straße", project_id="P1")) == ["Straße fechada"]
    assert contents(kc.find(P, query="café", project_id="P1")) == ["CAFÉ pronto"]

def test_access_rules_still_apply_on_rare_path(kc):
    cap(kc, "segredo raro do outro", project="P2", who=P2)
    assert kc.find(P, query="segredo") == []

def test_partial_overlap_scores(kc):
    cap(kc, "alfa beta")
    cap(kc, "alfa")
    got = kc.find(P, query="alfa beta", project_id="P1")
    assert [(e["content"], e["relevance_score"]) for e in got] == [("alfa beta", 1.0), ("alfa", 0.5)]

@needs_fts
def test_frequent_old_block_deferred_switch(kc, monkeypatch):
    monkeypatch.setattr(K, "_FTS_RARE_CAP", 30)
    for i in range(100):
        cap(kc, f"bloco antigo{i}")
    for i in range(500):
        cap(kc, f"outro assunto{i}")
    got = kc.find(P, query="bloco", project_id="P1", limit=20)
    assert contents(got) == [f"bloco antigo{i}" for i in range(99, 79, -1)]

@needs_fts
def test_frequent_word_newest_first(kc, monkeypatch):
    monkeypatch.setattr(K, "_FTS_RARE_CAP", 5)
    for i in range(50):
        cap(kc, f"comum {i}")
    assert contents(kc.find(P, query="comum", project_id="P1", limit=3)) == ["comum 49", "comum 48", "comum 47"]

@needs_fts
def test_direct_sql_update_keeps_index(kc):
    e = cap(kc, "texto velho")
    kc.db.execute("UPDATE knowledge_entries SET content = 'texto novissimo' WHERE id = ?", (e["id"],))
    assert contents(kc.find(P, query="novissimo", project_id="P1")) == ["texto novissimo"]
    assert kc.find(P, query="velho", project_id="P1") == []

@needs_fts
def test_direct_sql_delete_keeps_index(kc):
    e = cap(kc, "apagavel unico")
    kc.db.execute("DELETE FROM knowledge_entries WHERE id = ?", (e["id"],))
    cap(kc, "outra coisa")
    assert kc.find(P, query="apagavel", project_id="P1") == []

@needs_fts
def test_backfill_of_database_made_before_index(tmp_path, monkeypatch):
    tick = itertools.count()
    monkeypatch.setattr(K, "_now", lambda: f"2026-12-17T00:00:00.{next(tick):012d}+00:00")
    db = tmp_path / "k.db"
    c = sqlite3.connect(db); c.row_factory = sqlite3.Row
    kc = K.UnifiedKnowledgeCore(c, default_trust=K.KnowledgeTrust.LEGACY)
    cap(kc, "anterior ao indice", tags=["marcavelha"])
    for j in range(50):
        cap(kc, f"ruido {j}")
    # simula um banco criado pela versão sem P-M45
    for name in ("knowledge_fts_ai", "knowledge_fts_ad", "knowledge_fts_au"):
        c.execute("DROP TRIGGER " + name)
    c.execute("DROP TABLE knowledge_fts"); c.commit(); c.close()
    c = sqlite3.connect(db); c.row_factory = sqlite3.Row
    kc = K.UnifiedKnowledgeCore(c, default_trust=K.KnowledgeTrust.LEGACY)
    assert contents(kc.find(P, query="anterior", project_id="P1")) == ["anterior ao indice"]
    assert contents(kc.find(P, query="marcavelha", project_id="P1")) == ["anterior ao indice"]

@needs_fts
def test_reopen_does_not_duplicate_index(tmp_path, monkeypatch):
    tick = itertools.count()
    monkeypatch.setattr(K, "_now", lambda: f"2026-12-17T00:00:00.{next(tick):012d}+00:00")
    db = tmp_path / "k.db"
    c = sqlite3.connect(db); c.row_factory = sqlite3.Row
    cap(K.UnifiedKnowledgeCore(c, default_trust=K.KnowledgeTrust.LEGACY), "uma vez")
    c.close()
    for _ in range(3):
        c = sqlite3.connect(db); c.row_factory = sqlite3.Row
        kc = K.UnifiedKnowledgeCore(c, default_trust=K.KnowledgeTrust.LEGACY)
    n = c.execute("SELECT count(*) FROM knowledge_fts WHERE knowledge_fts MATCH 'vez'").fetchone()[0]
    assert n == 1
    assert len(kc.find(P, query="vez", project_id="P1")) == 1
