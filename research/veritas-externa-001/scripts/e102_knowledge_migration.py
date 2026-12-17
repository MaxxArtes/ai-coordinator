"""DUET-102: a troca global para busca verificada confere só o que o supervisor lê.

Uso: python3 -I -B e102_knowledge_migration.py <árvore> <rótulo>  (saída JSON por linha)
R1: supervisor só do P1 troca o modo global; conhecimento revisado do P2 some para os agentes do P2.
R2: mesmo cenário com supervisor que lê P1 e P2 (controle): troca recusada.
R3: limite max_vanish_ratio NaN, negativo, texto, booleano e >1.
R4: entrada privada do humano revisada: entra na conta da troca?
"""
import json, math, sqlite3, sys
tree, label = sys.argv[1], sys.argv[2]
sys.path.insert(0, tree + "/src")
from ai_coordinator.knowledge import (KnowledgeEvidenceLevel, KnowledgeKind, KnowledgePrincipal,
                                      KnowledgeTrust, KnowledgeVisibility, UnifiedKnowledgeCore)
from ai_coordinator.knowledge_migration import KnowledgeMigration, resolve_default_trust

def out(case, **kw):
    print(json.dumps(dict(tree=label, case=case, **kw), sort_keys=True, default=str))

class Clock:
    def __call__(self): return "2026-12-15T21:00:00+00:00"

def world():
    db = sqlite3.connect(":memory:"); db.row_factory = sqlite3.Row
    core = UnifiedKnowledgeCore(db, default_trust=KnowledgeTrust.INVESTIGATION, source_resolver={}.get, clock=Clock())
    human = KnowledgePrincipal("maxx", "human", frozenset({"P1", "P2"}))
    a1 = KnowledgePrincipal("a1", "agent", frozenset({"P1"}))
    a2 = KnowledgePrincipal("a2", "agent", frozenset({"P2"}))
    ids = {}
    for proj, ag, n in (("P1", a1, 1), ("P2", a2, 4)):
        for i in range(n):
            e = core.capture(ag, proj, KnowledgeKind.OBSERVATION, f"regra {proj} numero {i} porta do banco",
                             visibility=KnowledgeVisibility.PROJECT_SHARED)
            if proj == "P2":  # P1 fica só com observação não revisada (não some na troca)
                e = core.transition(human, e["id"], expected_revision=1, new_state="proposed", reason="r",
                                    new_evidence_level=KnowledgeEvidenceLevel.HUMAN_REVIEWED)
            ids.setdefault(proj, []).append(e["id"])
    return db, core, human, a1, a2, ids

def visible(db, who, proj):
    c = UnifiedKnowledgeCore(db, default_trust=resolve_default_trust(db, environ={}), source_resolver={}.get, clock=Clock())
    return len(c.find(who, query="regra", project_id=proj, limit=50))

# R1 e R2
for case, projs in (("R1_supervisor_so_P1", {"P1"}), ("R2_controle_supervisor_P1_P2", {"P1", "P2"})):
    db, core, human, a1, a2, ids = world()
    sup = KnowledgePrincipal("sup", "supervisor", frozenset(projs))
    mig = KnowledgeMigration(core)
    before = visible(db, a2, "P2")
    inv = mig.inventory(sup)
    res = mig.switch_to_verified(sup, max_vanish_ratio=0.0)
    after = visible(db, a2, "P2")
    full = KnowledgeMigration(core).inventory(KnowledgePrincipal("aud", "supervisor", frozenset({"P1", "P2"})))
    out(case, vanish_ratio_visto=inv["vanish_ratio"], would_vanish_visto=len(inv["would_vanish"]),
        would_vanish_real=len(full["would_vanish"]), switched=res["switched"],
        modo_gravado=resolve_default_trust(db, environ={}), p2_visiveis_antes=before, p2_visiveis_depois=after)

# R3 limites
for name, thr in (("nan", float("nan")), ("neg", -0.5), ("texto", "0.9"), ("bool_true", True), ("acima_de_1", 5.0), ("controle_0", 0.0)):
    db, core, human, a1, a2, ids = world()
    sup = KnowledgePrincipal("sup", "supervisor", frozenset({"P1", "P2"}))
    mig = KnowledgeMigration(core)
    try:
        res = mig.switch_to_verified(sup, max_vanish_ratio=thr)
        r = {"switched": res["switched"], "vanish_ratio": res["inventory"]["vanish_ratio"]}
    except Exception as exc:
        r = {"erro": type(exc).__name__}
    log = core.migration_log()
    out("R3_limite_" + name, modo_gravado=resolve_default_trust(db, environ={}),
        detalhe_log=(log[-1]["detail"] if log else None), **r)

# R4 privada do humano
db, core, human, a1, a2, ids = world()
e = core.capture(human, "P1", KnowledgeKind.OBSERVATION, "regra privada do humano porta",
                 visibility=KnowledgeVisibility.PRIVATE_HUMAN)
try:
    e = core.transition(human, e["id"], expected_revision=1, new_state="proposed", reason="r",
                        new_evidence_level=KnowledgeEvidenceLevel.HUMAN_REVIEWED)
    ok = True
except Exception as exc:
    ok = type(exc).__name__
sup = KnowledgePrincipal("sup", "supervisor", frozenset({"P1", "P2"}))
inv = KnowledgeMigration(core).inventory(sup)
h_inv = None
try:
    KnowledgeMigration(core).inventory(human); h_inv = "humano pode"
except Exception as exc:
    h_inv = type(exc).__name__
c_inv = UnifiedKnowledgeCore(db, default_trust=KnowledgeTrust.INVESTIGATION, source_resolver={}.get, clock=Clock())
c_ver = UnifiedKnowledgeCore(db, default_trust=KnowledgeTrust.VERIFIED, source_resolver={}.get, clock=Clock())
out("R4_privada_humano", revisada=ok, supervisor_conta=len(inv["would_vanish"]),
    total_ativas_supervisor=inv["total_active"],
    humano_ve_investigation=len(c_inv.find(human, query="privada", project_id="P1")),
    humano_ve_verified=len(c_ver.find(human, query="privada", project_id="P1")))
