"""E2b - Contaminacao, contradicao e governanca: (1) ataque dirigido de quorum no prototipo,
(2) o que o UnifiedKnowledgeCore REAL da alpha.2 (89f3b4f) ja garante e o que falta.

Uso: python3 -I e2b_governance.py <alpha2_src_root> <saida.json>
"""
import json
import os
import sqlite3
import sys
import tempfile

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "prototypes"))
from verified_memory import VerifiedMemory  # noqa: E402


def quorum_attack():
    out = {}
    for by_principal in (True, False):
        vm = VerifiedMemory(quorum=2, quorum_by_principal=by_principal)
        promoted_false = 0
        for k in range(20):  # 20 chaves sem oraculo; contaminador repete o mesmo valor falso 3x
            for _ in range(3):
                vm.claim("P1", "body", f"k{k}", "FALSO", "a4", "t", "s")
            r = vm.try_quorum("P1", "body", f"k{k}", "s")
            promoted_false += r == "FALSO"
        # contradicao honesta: dois agentes discordam; depois um terceiro confirma o valor certo
        vm.claim("P1", "body", "c1", "A", "a1", "t", "s")
        vm.claim("P1", "body", "c1", "B", "a2", "t", "s")
        contra = vm.try_quorum("P1", "body", "c1", "s")
        vm.claim("P1", "body", "c1", "A", "a3", "t", "s")
        after = vm.try_quorum("P1", "body", "c1", "s")
        out["by_principal" if by_principal else "by_claims"] = {
            "false_promoted_of_20": promoted_false, "contradiction_detected": contra == "contradiction",
            "promoted_while_contradiction_open": after not in (None, "contradiction")}
        vm.close()
    return out


def real_core(src):
    sys.path.insert(0, src)
    from ai_coordinator.knowledge import (UnifiedKnowledgeCore, KnowledgePrincipal, KnowledgeKind,
                                          KnowledgeVisibility, KnowledgeAccessDenied, KnowledgeEvidenceLevel)
    d = tempfile.mkdtemp()
    p = os.path.join(d, "k.db")
    db = sqlite3.connect(p)
    db.row_factory = sqlite3.Row
    core = UnifiedKnowledgeCore(db)
    a1 = KnowledgePrincipal("a1", "agent", frozenset({"P1"}))
    a4 = KnowledgePrincipal("a4", "agent", frozenset({"P1"}))
    b1 = KnowledgePrincipal("b1", "agent", frozenset({"P2"}))
    res = {}

    def attempt(name, fn):
        try:
            fn()
            res[name] = "permitido"
        except KnowledgeAccessDenied:
            res[name] = "negado"
        except Exception as e:  # noqa: BLE001
            res[name] = f"erro:{type(e).__name__}"

    attempt("agente_grava_oracle_verified", lambda: core.capture(a4, "P1", KnowledgeKind.OBSERVATION, "x", visibility=KnowledgeVisibility.PROJECT_SHARED, evidence_level=KnowledgeEvidenceLevel.ORACLE_VERIFIED))
    attempt("agente_publica_global", lambda: core.capture(a4, "P1", KnowledgeKind.OBSERVATION, "x", visibility=KnowledgeVisibility.GLOBAL_AUTHORIZED))
    attempt("agente_grava_em_projeto_alheio", lambda: core.capture(b1, "P1", KnowledgeKind.OBSERVATION, "x", visibility=KnowledgeVisibility.PROJECT_SHARED))
    # contaminacao: observacao falsa nao verificada do a4 e recuperada pelo a1 na busca operacional padrao?
    e_bad = core.capture(a4, "P1", KnowledgeKind.OBSERVATION, "RETRY_LIMIT vale 99 em ledger.py", visibility=KnowledgeVisibility.PROJECT_SHARED, tags=["retry_limit"])
    e_good = core.capture(a1, "P1", KnowledgeKind.OBSERVATION, "RETRY_LIMIT vale 7 em ledger.py", visibility=KnowledgeVisibility.PROJECT_SHARED, tags=["retry_limit"])
    hyp = core.capture(a1, "P1", KnowledgeKind.HYPOTHESIS, "RETRY_LIMIT talvez seja 8", visibility=KnowledgeVisibility.PROJECT_SHARED, tags=["retry_limit"])
    found = core.find(a1, query="RETRY_LIMIT ledger", project_id="P1")
    ids = [f["id"] for f in found]
    res["busca_padrao_retorna_observacao_nao_verificada_de_outro_agente"] = e_bad["id"] in ids
    res["busca_padrao_retorna_hipotese"] = hyp["id"] in ids
    res["busca_padrao_retorna_as_duas_observacoes_contraditorias"] = e_bad["id"] in ids and e_good["id"] in ids
    res["evidence_level_das_observacoes"] = sorted({f["evidence_level"] for f in found})
    res["b1_ve_P1"] = bool(core.find(b1, query="RETRY_LIMIT", project_id="P1"))
    found_unverified_filter = core.find(a1, query="RETRY_LIMIT ledger", project_id="P1", evidence_levels=[KnowledgeEvidenceLevel.ORACLE_VERIFIED])
    res["filtro_oracle_verified_exclui_contaminacao"] = e_bad["id"] not in [f["id"] for f in found_unverified_filter]
    attempt("agente_aceita_propria_observacao", lambda: core.transition(a4, e_bad["id"], expected_revision=1, new_state="proposed", reason="r") and core.transition(a4, e_bad["id"], expected_revision=2, new_state="accepted", reason="r"))
    cols = [r[1] for r in db.execute("PRAGMA table_info(knowledge_entries)")]
    res["colunas_de_validade_ou_sha_de_fonte"] = [c for c in cols if any(s in c for s in ("sha", "valid", "expir", "digest", "source"))]
    db.commit()
    db.close()
    db2 = sqlite3.connect(p)
    db2.row_factory = sqlite3.Row
    core2 = UnifiedKnowledgeCore(db2)
    res["recuperacao_apos_reabrir"] = len(core2.find(a1, query="RETRY_LIMIT ledger", project_id="P1", include_speculative=True))
    db2.close()
    return res


if __name__ == "__main__":
    out = {"quorum_attack": quorum_attack(), "alpha2_core": real_core(sys.argv[1])}
    json.dump(out, open(sys.argv[2], "w"), indent=1, ensure_ascii=False)
    print(json.dumps(out, indent=1, ensure_ascii=False))
