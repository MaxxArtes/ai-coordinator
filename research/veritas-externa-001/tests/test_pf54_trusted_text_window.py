"""P-F54 (DUET-054): busca verificada por texto não pode ser escondida por entradas não verificadas.
Rodar com PYTHONPATH=<arvore com I1-verified do PROBATIO 002>/src. Sem P-F54, mi falha em T2 e mi+integração falha em T1."""
import hashlib, itertools, sqlite3
import pytest
K = pytest.importorskip("ai_coordinator.knowledge")
if not hasattr(K, "KnowledgeTrust"):
    pytest.skip("árvore sem a camada I1-verified", allow_module_level=True)
SUP = K.KnowledgePrincipal("sup", "supervisor", frozenset({"P1"}))
AG = K.KnowledgePrincipal("ag", "agent", frozenset({"P1"}))
def H(s): return hashlib.sha256(s.encode()).hexdigest()
N = 150

def core(sources=None):
    tick = itertools.count(); src = sources if sources is not None else {"src/net.py": H("v1")}
    c = sqlite3.connect(":memory:"); c.row_factory = sqlite3.Row
    kc = K.UnifiedKnowledgeCore(c, default_trust=K.KnowledgeTrust.VERIFIED, source_resolver=lambda r: src.get(r),
                                clock=lambda: "2026-12-17T00:%02d:%02d.%06dZ" % ((n := next(tick)) // 60000 % 60, n // 1000 % 60, n % 1000000))
    return kc, src

def put(kc, text, trusted=False, promote_only=False, fact=None, ref="src/net.py", sha=None):
    e = kc.capture(AG, "P1", K.KnowledgeKind.OBSERVATION, text, visibility=K.KnowledgeVisibility.PROJECT_SHARED)
    if fact:
        kc.declare_fact(AG, e["id"], fact_kind="constant", fact_key=fact[0], value=fact[1])
    if trusted or promote_only:
        kc.db.execute("UPDATE knowledge_entries SET evidence_level='human_reviewed', nature='validated_finding' WHERE id=?", (e["id"],)); kc.db.commit()
    if trusted:
        kc.bind_source(SUP, e["id"], source_ref=ref, source_sha256=sha or H("v1"))
    return e["id"]

def q(kc): return kc.find_trusted(SUP, query="porta servidor testes", project_id="P1")

def test_old_trusted_survives_newer_unverified_flood():
    kc, _ = core(); good = put(kc, "porta do servidor de testes 8080", trusted=True)
    for j in range(N): put(kc, f"porta do servidor de testes nota {j}")
    r = q(kc); assert r["status"] == "known" and [e["id"] for e in r["entries"]] == [good]

def test_new_trusted_survives_older_unverified_flood():
    kc, _ = core()
    for j in range(N): put(kc, f"porta do servidor de testes nota {j}")
    good = put(kc, "porta do servidor de testes 8080", trusted=True)
    r = q(kc); assert r["status"] == "known" and [e["id"] for e in r["entries"]] == [good]

def test_promoted_but_unbound_entries_do_not_fill_the_window():
    kc, _ = core(); good = put(kc, "porta do servidor de testes 8080", trusted=True)
    for j in range(N): put(kc, f"porta do servidor de testes nota {j}", promote_only=True)
    r = q(kc); assert r["status"] == "known" and [e["id"] for e in r["entries"]] == [good]

def test_conflict_still_detected_under_flood():
    kc, _ = core()
    a = put(kc, "porta do servidor de testes 8080", trusted=True, fact=("porta", "8080"))
    for j in range(N): put(kc, f"porta do servidor de testes nota {j}")
    b = put(kc, "porta do servidor de testes 9090", trusted=True, fact=("porta", "9090"))
    r = q(kc); assert r["status"] == "conflict" and r["entries"] == []
    assert sorted(r["conflicts"][0]["entry_ids"]) == sorted([a, b])

def test_stale_source_still_withheld():
    kc, src = core(); put(kc, "porta do servidor de testes 8080", trusted=True)
    src["src/net.py"] = H("v2")
    r = q(kc); assert r["status"] == "unknown" and r["withheld"].get("stale_source") == 1

def test_legacy_find_is_unchanged():
    kc, _ = core(); put(kc, "porta do servidor de testes 8080", trusted=True)
    for j in range(5): put(kc, f"porta do servidor de testes nota {j}")
    res = kc.find(SUP, query="porta servidor testes", project_id="P1", include_speculative=True, trust=K.KnowledgeTrust.LEGACY)
    assert len(res) == 6

def _good_first_then(kc, make_noise):
    good = put(kc, "porta do servidor de testes 8080", trusted=True)
    for j in range(N): make_noise(j)
    return good

def test_bound_but_unverified_entries_do_not_fill_the_window():
    kc, _ = core()
    def noise(j):
        e = put(kc, f"porta do servidor de testes nota {j}")
        kc.bind_source(SUP, e, source_ref="src/net.py", source_sha256=H("v1"))
    good = _good_first_then(kc, noise)
    r = q(kc); assert r["status"] == "known" and [e["id"] for e in r["entries"]] == [good]

def test_archived_trusted_entries_do_not_fill_the_window():
    kc, _ = core()
    def noise(j):
        e = put(kc, f"porta do servidor de testes nota {j}", trusted=True)
        rev = kc.get(SUP, e)["revision"]
        kc.transition(SUP, e, expected_revision=rev, new_state=K.KnowledgeState.ARCHIVED, reason="obsoleta")
    good = _good_first_then(kc, noise)
    r = q(kc); assert r["status"] == "known" and [e["id"] for e in r["entries"]] == [good]

def test_invalidated_bindings_do_not_fill_the_window():
    kc, src = core({"src/net.py": H("v1"), "src/old.py": H("v1")})
    good = _good_first_then(kc, lambda j: put(kc, f"porta do servidor de testes nota {j}", trusted=True, ref="src/old.py"))
    src["src/old.py"] = H("v2"); assert kc.invalidate_source(SUP, "src/old.py", H("v2")) == N
    r = q(kc); assert r["status"] == "known" and [e["id"] for e in r["entries"]] == [good]

def test_withheld_keeps_counting_only_the_original_window():
    # contrato de diagnóstico de antes: withheld fala da janela de 100, não das entradas acrescentadas
    kc, src = core(); put(kc, "porta do servidor de testes 8080", trusted=True)
    for j in range(N): put(kc, f"porta do servidor de testes nota {j}")
    src["src/net.py"] = H("v2")
    r = q(kc); assert r["status"] == "unknown" and sum(r["withheld"].values()) == 100
