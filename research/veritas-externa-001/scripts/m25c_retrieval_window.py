"""DUET-025 · H25.1/H25.2/H25.3: a janela fixa de find()/find_trusted() esconde a versão atual de um fato.
Base: main + I1-verified + I2-migration (PROBATIO 002), núcleo UnifiedKnowledgeCore, sem gateway.
find_trusted pede find(limit=100); find lê no máximo as 1000 entradas mais NOVAS e depois ordena empates
de relevância da mais ANTIGA para a mais nova, cortando em 100.
Cenários (para cada N):
  W1 conflito escondido: N entradas antigas confiáveis com valor A + 1 nova confiável com valor B (mesma chave).
     Correto: "conflict". Falha grave: "known" só com A (resposta errada servida como verificada).
  W2 versão atual escondida: N antigas com valor A presas a uma fonte que mudou (stale) + 1 nova confiável B.
     Correto: "known" B. Falha: "unknown".
  W3 esquecimento: 1 entrada confiável B + N entradas novas de outros assuntos no mesmo projeto.
     Correto: "known" B. Falha: "unknown".
Uso: PYTHONPATH=<arvore>/src python3 -P m25c_retrieval_window.py OUT.json [--fixed]
--fixed aplica a proposta P-M25 (consulta por chave de fato direto no índice, sem janela, versão mais nova primeiro)."""
import hashlib, itertools, json, sqlite3, sys
from ai_coordinator.knowledge import (KnowledgeKind, KnowledgePrincipal, KnowledgeTrust, KnowledgeVisibility,
                                      UnifiedKnowledgeCore)
SUP = KnowledgePrincipal("sup", "supervisor", frozenset({"P1"}))
AG = KnowledgePrincipal("ag", "agent", frozenset({"P1"}))
def H(s): return hashlib.sha256(s.encode()).hexdigest()

def core():
    tick = itertools.count()
    sources = {}
    c = sqlite3.connect(":memory:"); c.row_factory = sqlite3.Row
    kc = UnifiedKnowledgeCore(c, default_trust=KnowledgeTrust.VERIFIED, source_resolver=lambda ref: sources.get(ref),
                              clock=lambda: f"2026-12-17T00:{next(tick) // 60 % 60:02d}:{next(tick) % 60:02d}.{next(tick):09d}Z")
    return kc, sources

def put(kc, key, value, ref, sha, trusted=True):
    e = kc.capture(AG, "P1", KnowledgeKind.OBSERVATION, f"{key} vale {value}", visibility=KnowledgeVisibility.PROJECT_SHARED)
    kc.declare_fact(AG, e["id"], fact_kind="constant", fact_key=key, value=str(value))
    if trusted:  # mesmo caminho do protótipo de gateway (m15b): promoção + vínculo de fonte pelo supervisor
        kc.db.execute("UPDATE knowledge_entries SET evidence_level='human_reviewed', nature='validated_finding' WHERE id=?", (e["id"],)); kc.db.commit()
        kc.bind_source(SUP, e["id"], source_ref=ref, source_sha256=sha)
    return e["id"]

def lookup(kc, key, fixed):
    if not fixed:
        return kc.find_trusted(SUP, query=key, project_id="P1", fact_kind="constant", fact_key=key)
    # P-M25: candidatos pelo índice (fact_kind, fact_key), mais novos primeiro, todos os ativos da chave
    ids = [r[0] for r in kc.db.execute(
        "SELECT e.id FROM knowledge_facts f JOIN knowledge_entries e ON e.id=f.entry_id "
        "WHERE f.fact_kind=? AND f.fact_key=? AND e.project_id=? ORDER BY e.created_at DESC, e.id DESC", ("constant", key, "P1"))]
    recs = [kc.get(SUP, i) for i in ids]
    facts = kc._rows_by_entry("knowledge_facts", ids); validity = kc._rows_by_entry("knowledge_validity", ids)
    now = kc._clock(); trusted = [r for r in recs if r and kc._trust_verdict(r, now, None, validity.get(r["id"])) == "trusted"]
    digests = {facts[r["id"]]["value_digest"] for r in trusted}
    if len(digests) > 1: return {"status": "conflict", "entries": []}
    return {"status": "known" if trusted else "unknown", "entries": trusted[:1]}

def vals(res): return sorted({e["content"].split(" vale ")[1] for e in res["entries"]})

def run(n, fixed):
    out = {}
    kc, src = core(); src["attest/k"] = H("att")
    for _ in range(n): put(kc, "k1", "A", "attest/k", H("att"))
    put(kc, "k1", "B", "attest/k", H("att")); r = lookup(kc, "k1", fixed)
    out["W1"] = {"status": r["status"], "values": vals(r), "wrong": r["status"] == "known" and "B" not in vals(r)}
    kc, src = core(); src["src/k1.py"] = H("v1")
    for _ in range(n): put(kc, "k1", "A", "src/k1.py", H("v1"))
    src["src/k1.py"] = H("v2"); put(kc, "k1", "B", "src/k1.py", H("v2")); r = lookup(kc, "k1", fixed)
    out["W2"] = {"status": r["status"], "values": vals(r), "lost": r["status"] != "known"}
    kc, src = core(); src["src/k1.py"] = H("v1"); put(kc, "k1", "B", "src/k1.py", H("v1"))
    for j in range(n): put(kc, f"z{j}", "x", "src/k1.py", H("v1"), trusted=False)
    r = lookup(kc, "k1", fixed)
    out["W3"] = {"status": r["status"], "values": vals(r), "lost": r["status"] != "known"}
    return out

if __name__ == "__main__":
    fixed = "--fixed" in sys.argv
    res = {"variant": "P-M25" if fixed else "base", "by_n": {n: run(n, fixed) for n in (1, 10, 50, 99, 100, 101, 200, 999, 1000, 1001, 1500)}}
    print(json.dumps(res, indent=1)); open(sys.argv[1], "w").write(json.dumps(res))
