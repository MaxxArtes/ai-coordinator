"""DUET-028 · teste diferencial de P-M25: em bases pequenas (sem atingir a janela), find_trusted com P-M25 deve dar
o MESMO resultado que a base (status, conjunto de conteúdos, conflitos) para vários principais, visibilidades e
projetos. Mede também se P-M25 vaza algo que a base esconde (permissão).
Uso: PYTHONPATH=<arvore>/src python3 -P m25e_differential.py OUT.json [n_seeds]"""
import hashlib, itertools, json, random, sqlite3, sys
from ai_coordinator.knowledge import (KnowledgeAccessDenied, KnowledgeKind, KnowledgePrincipal, KnowledgeTrust, KnowledgeVisibility,
                                      UnifiedKnowledgeCore)
def H(s): return hashlib.sha256(s.encode()).hexdigest()
AG1 = KnowledgePrincipal("ag1", "agent", frozenset({"P1"}))
AG2 = KnowledgePrincipal("ag2", "agent", frozenset({"P2"}))
HUM = KnowledgePrincipal("hum", "human", frozenset({"P1", "P2"}), can_read_global=True, can_publish_global=True)
SUP1 = KnowledgePrincipal("sup1", "supervisor", frozenset({"P1"}))
SUPG = KnowledgePrincipal("supg", "supervisor", frozenset({"P1", "P2"}), can_read_global=True, can_publish_global=True)
READERS = {"ag1": AG1, "ag2": AG2, "hum": HUM, "sup1": SUP1, "supg": SUPG,
           "hum_other": KnowledgePrincipal("hum2", "human", frozenset({"P1"})),
           "nobody": KnowledgePrincipal("nb", "agent", frozenset())}

def one(seed):
    rnd = random.Random(seed)
    tick = itertools.count()
    sources = {"s/a": H("a1"), "s/b": H("b1")}
    c = sqlite3.connect(":memory:"); c.row_factory = sqlite3.Row
    kc = UnifiedKnowledgeCore(c, default_trust=KnowledgeTrust.VERIFIED, source_resolver=lambda ref: sources.get(ref),
                              clock=lambda: f"2026-12-17T01:00:00.{next(tick):09d}Z")
    for _ in range(rnd.randint(5, 45)):
        key = rnd.choice(["k1", "k2", "k3"]); val = rnd.choice("ABC"); proj = rnd.choice(["P1", "P2"])
        vis = rnd.choice([KnowledgeVisibility.PROJECT_SHARED] * 3 + [KnowledgeVisibility.PRIVATE_HUMAN, KnowledgeVisibility.GLOBAL_AUTHORIZED])
        author = HUM if vis != KnowledgeVisibility.PROJECT_SHARED else rnd.choice([AG1 if proj == "P1" else AG2, HUM])
        e = kc.capture(author, proj, KnowledgeKind.OBSERVATION, f"{key} vale {val} n{rnd.randint(0, 9999)}", visibility=vis)
        kc.declare_fact(author, e["id"], fact_kind=rnd.choice(["constant", "constant", "config"]), fact_key=key, value=val)
        if rnd.random() < 0.7:
            kc.db.execute("UPDATE knowledge_entries SET evidence_level=?, nature='validated_finding' WHERE id=?",
                          (rnd.choice(["human_reviewed", "oracle_verified"]), e["id"])); kc.db.commit()
            ref = rnd.choice(["s/a", "s/b"])
            try:
                kc.bind_source(SUPG, e["id"], source_ref=ref, source_sha256=sources[ref])
            except KnowledgeAccessDenied:  # entrada privada de humano: o supervisor não a enxerga e não vincula fonte
                pass
        if rnd.random() < 0.1:
            sources["s/b"] = H(f"b{rnd.randint(2, 9)}")  # a fonte muda: versões presas a ela ficam velhas
    out = {}
    for rname, pr in READERS.items():
        for key in ("k1", "k2", "k3"):
            for proj in (None, "P1", "P2"):
                for fk in ("constant", None):
                    r = kc.find_trusted(pr, query=key, project_id=proj, fact_kind=fk, fact_key=key, limit=100)
                    out[f"{rname}|{key}|{proj}|{fk}"] = {
                        "status": r["status"], "contents": sorted(e["content"] for e in r["entries"]),
                        "conflicts": sorted(len(x["entry_ids"]) for x in r["conflicts"]),
                        "withheld": dict(sorted(r["withheld"].items()))}
    return out

if __name__ == "__main__":
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 100
    json.dump({str(s): one(s) for s in range(n)}, open(sys.argv[1], "w"), sort_keys=True)
