"""DUET-054 · H54: na busca por texto (sem chave de fato), find_trusted pede só 100 candidatos a find(LEGACY)
e depois filtra confiança. Qualquer agente que escreva 100 entradas com as mesmas palavras esconde um fato
verificado; qual lado perde depende de como find desempata (mi: mais antiga primeiro; com P-M39: mais nova).
T1: 1 entrada confiável ANTIGA + N entradas novas não verificadas com as mesmas palavras.
T2: N entradas antigas não verificadas + 1 entrada confiável NOVA.
Correto nos dois: status "known" com a entrada confiável.
Uso: PYTHONPATH=<arvore>/src python3 -P e54_trusted_text_window.py OUT.json"""
import hashlib, itertools, json, sqlite3, sys
from ai_coordinator.knowledge import (KnowledgeKind, KnowledgePrincipal, KnowledgeTrust, KnowledgeVisibility,
                                      UnifiedKnowledgeCore)
SUP = KnowledgePrincipal("sup", "supervisor", frozenset({"P1"}))
AG = KnowledgePrincipal("ag", "agent", frozenset({"P1"}))
def H(s): return hashlib.sha256(s.encode()).hexdigest()

def core():
    tick = itertools.count(); sources = {"src/net.py": H("v1")}
    c = sqlite3.connect(":memory:"); c.row_factory = sqlite3.Row
    kc = UnifiedKnowledgeCore(c, default_trust=KnowledgeTrust.VERIFIED, source_resolver=lambda ref: sources.get(ref),
                              clock=lambda: "2026-12-17T%02d:%02d:%02d.%06dZ" % divmod_t(next(tick)))
    return kc

def divmod_t(n):
    return (n // 3600000) % 24, (n // 60000) % 60, (n // 1000) % 60, n % 1000000

def put(kc, text, trusted):
    e = kc.capture(AG, "P1", KnowledgeKind.OBSERVATION, text, visibility=KnowledgeVisibility.PROJECT_SHARED)
    if trusted:  # mesmo caminho de m25c: promoção + vínculo de fonte pelo supervisor
        kc.db.execute("UPDATE knowledge_entries SET evidence_level='human_reviewed', nature='validated_finding' WHERE id=?", (e["id"],)); kc.db.commit()
        kc.bind_source(SUP, e["id"], source_ref="src/net.py", source_sha256=H("v1"))
    return e["id"]

def scenario(order, n):
    kc = core()
    if order == "T1":
        good = put(kc, "porta do servidor de testes 8080", True)
        for j in range(n): put(kc, f"porta do servidor de testes nota {j}", False)
    else:
        for j in range(n): put(kc, f"porta do servidor de testes nota {j}", False)
        good = put(kc, "porta do servidor de testes 8080", True)
    r = kc.find_trusted(SUP, query="porta servidor testes", project_id="P1")
    return {"status": r["status"], "found": any(e["id"] == good for e in r["entries"])}

if __name__ == "__main__":
    res = {o: {n: scenario(o, n) for n in (1, 50, 99, 100, 101, 300)} for o in ("T1", "T2")}
    print(json.dumps({o: {n: v["found"] for n, v in d.items()} for o, d in res.items()}))
    open(sys.argv[1], "w").write(json.dumps(res, indent=1))
