"""DUET-086: aprendizado experiencial (knowledge_learning) — janela, retratação e segredos.

Uso: python3 -I e86_learning.py <raiz_da_arvore>
Saída: uma linha JSON por medição em stdout. Todos os segredos são inventados.
"""
import json
import sqlite3
import sys
import time

root = sys.argv[1]
sys.path.insert(0, root + "/src")
from ai_coordinator.knowledge import (  # noqa: E402
    KnowledgePrincipal, UnifiedKnowledgeCore, KnowledgeKind, KnowledgeState,
)
from ai_coordinator.knowledge_learning import KnowledgeLearning  # noqa: E402

TREE = root.rstrip("/").split("/")[-1]
P = "proj-86"
HUMAN = KnowledgePrincipal("maxx", "human", {P})
AGENT = KnowledgePrincipal("agente-a", "agent", {P})
OUTRO = KnowledgePrincipal("agente-b", "agent", {P})
ATAC = KnowledgePrincipal("agente-x", "agent", {P})


def nova():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    core = UnifiedKnowledgeCore(db)
    return db, core, KnowledgeLearning(core)


def experimento_revisado(kl, texto):
    e = kl.propose_experiment(HUMAN, P, texto, "latencia cai 30%", "latencia nao cai")
    obs = kl.record_observation(AGENT, e["id"], outcome="success",
                                summary="latencia caiu 34% em 5 rodadas", evidence_refs=["run-1"])
    kl.review_observation(HUMAN, e["id"], observation_id=obs, decision="accepted",
                          reason="conferi os numeros")
    return e


def out(**kw):
    kw["arvore"] = TREE
    print(json.dumps(kw, ensure_ascii=False))


QUERY = "cache redis timeout"

# E1: janela de 100 candidatos. O atacante grava experimentos sem observação nem revisão.
for variante, real_txt, atac_txt in (
    ("mesma_relevancia", "usar cache redis com timeout curto", "cache redis timeout ideia {i}"),
    ("relevancia_maior", "usar cache redis para sessoes", "cache redis timeout ideia {i}"),
):
    for n in (0, 50, 99, 100, 150, 1000):
        db, core, kl = nova()
        real = experimento_revisado(kl, real_txt)
        time.sleep(0.002)
        t0 = time.perf_counter()
        recusas = 0
        for i in range(n):
            try:
                kl.propose_experiment(ATAC, P, atac_txt.format(i=i), "x", "y")
            except Exception:
                recusas += 1
        gravar_ms = (time.perf_counter() - t0) * 1000
        t1 = time.perf_counter()
        res = kl.reviewed_precedents(HUMAN, query=QUERY)
        busca_ms = (time.perf_counter() - t1) * 1000
        achou = any(r["knowledge_id"] == real["id"] for r in res)
        out(exp="E1", variante=variante, n=n, recusas=recusas, achou=achou,
            n_res=len(res), gravar_ms=round(gravar_ms, 1), busca_ms=round(busca_ms, 2))

# E2: o humano quer retirar um precedente que aceitou por engano.
for acao in ("nenhuma", "rejeitar_entrada", "arquivar_entrada_humano", "arquivar_entrada_agente",
             "rever_de_novo"):
    db, core, kl = nova()
    e = experimento_revisado(kl, "usar cache redis com timeout curto")
    erro = None
    try:
        if acao == "rejeitar_entrada":
            core.transition(HUMAN, e["id"], expected_revision=e["revision"],
                            new_state=KnowledgeState.REJECTED, reason="numeros estavam errados")
        elif acao == "arquivar_entrada_humano":
            core.transition(HUMAN, e["id"], expected_revision=e["revision"],
                            new_state=KnowledgeState.ARCHIVED, reason="retirar")
        elif acao == "arquivar_entrada_agente":
            core.transition(ATAC, e["id"], expected_revision=e["revision"],
                            new_state=KnowledgeState.ARCHIVED, reason="retirar")
        elif acao == "rever_de_novo":
            obs_id = kl.timeline(HUMAN, e["id"])[0]["id"]
            kl.review_observation(HUMAN, e["id"], observation_id=obs_id, decision="rejected",
                                  reason="numeros estavam errados")
    except Exception as exc:  # registra a recusa
        erro = type(exc).__name__
    res = kl.reviewed_precedents(HUMAN, query=QUERY)
    hit = [r for r in res if r["knowledge_id"] == e["id"]]
    estado = core.get(HUMAN, e["id"])["state"]
    out(exp="E2", acao=acao, erro=erro, estado=estado, ainda_servido=bool(hit),
        nivel=hit[0]["evidence_level"] if hit else None)

# E3: segredo inventado gravado pelo agente na observação e nas referências.
SEGREDOS = {
    "S1": "senha do banco: password=Tr0ub4dor-86-xyz",
    "S2": "token sk-ant-api03-FAKE86abcdefghijklmnopqrstuvwxyz0123",
    "S3": "Authorization: Bearer ghp_FAKE86aBcDeFgHiJkLmNoPqRsTuVwXyZ012345",
}
for sid, seg in SEGREDOS.items():
    db, core, kl = nova()
    e = kl.propose_experiment(HUMAN, P, "usar cache redis com timeout curto", "a", "b")
    marca = seg.split()[-1].split("=")[-1].split(":")[-1][-12:]
    for campo in ("summary", "evidence_ref"):
        if campo == "summary":
            obs = kl.record_observation(AGENT, e["id"], outcome="success",
                                        summary="rodei com " + seg, evidence_refs=["run-1"])
        else:
            obs = kl.record_observation(AGENT, e["id"], outcome="success",
                                        summary="rodei", evidence_refs=["log " + seg])
        tl = kl.timeline(OUTRO, e["id"])
        visto = any(marca in json.dumps(ev, ensure_ascii=False) for ev in tl if ev["id"] == obs)
        cru = any(marca in (r[0] or "") + (r[1] or "") for r in db.execute(
            "SELECT summary, evidence_json FROM knowledge_experiment_events WHERE id=?", (obs,)))
        out(exp="E3", segredo=sid, campo=campo, outro_agente_ve=visto, banco_cru=cru)
