"""DUET-090: a reconstrução de rota alternativa (route-reconstruct) preserva as dependências que promete?
O resumo que o humano lê para aprovar descreve o que muda? Nenhum agente real roda; planos inventados.

Uso: python3 -I -B e90_reconstruction.py <raiz_da_arvore> [rotulo] -> uma linha JSON por caso.
Plano base (revisão 1): a -> f -> b -> c ; a -> d -> c ; f falhou (blocked), a está pending.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

root = sys.argv[1].rstrip("/")
LABEL = sys.argv[2] if len(sys.argv) > 2 else root.split("/")[-1]
sys.path.insert(0, root + "/src")
os.environ.pop("AI_COORDINATOR_ROLE", None)
from ai_coordinator.storage import Store  # noqa: E402
from ai_coordinator.dag import get_ready_nodes, PlanNode, PlanEdge  # noqa: E402

BASE_NODES = [
    {"node_id": "a", "title": "Preparar dados"},
    {"node_id": "f", "title": "Migrar banco", "status": "blocked"},
    {"node_id": "b", "title": "Rodar testes da migracao"},
    {"node_id": "c", "title": "Publicar"},
    {"node_id": "d", "title": "Gerar documentacao"},
]
BASE_EDGES = [("a", "f"), ("f", "b"), ("b", "c"), ("a", "d"), ("d", "c")]


def emit(**kw):
    print(json.dumps({"arvore": LABEL, **kw}, ensure_ascii=False), flush=True)


def novo(nodes=None):
    base = Path(tempfile.mkdtemp(prefix="e90_")).resolve()
    proj = base / "proj"
    proj.mkdir()
    s = Store(root=base / "coord")
    t = s.new(project=str(proj), goal="e90", mirror=False)
    s.create_plan_revision(t["id"], nodes=nodes or BASE_NODES,
                           edges=[{"from_node": x, "to_node": y} for x, y in BASE_EDGES], summary="Plano base")
    return s, t["id"], base


def preds(nodes, edges):
    p = {n: set() for n in nodes}
    for e in edges:
        p[e.to_node].add(e.from_node)
    return {k: sorted(v) for k, v in sorted(p.items())}


def ancestrais(pr, n):
    vistos, pilha = set(), list(pr.get(n, []))
    while pilha:
        x = pilha.pop()
        if x not in vistos:
            vistos.add(x)
            pilha.extend(pr.get(x, []))
    return vistos


def ativa(s, prop):
    s.resolve_trajectory_proposal(prop.id, "approved")
    return s.activate_trajectory_proposal(prop.id)


def caso(nome, rep_nodes, rep_edges=None, recon=None, nodes=None, failed="f", ativar=True, extra=None):
    s, tid, _ = novo(nodes)
    out = {"e": nome}
    try:
        pv = s.preview_alternative_route(tid, 1, failed, rep_nodes, replacement_edges=rep_edges,
                                         reconnection_node_id=recon)
        out["preview_avisos"] = pv.warnings
        out["preview_nao_afetados"] = pv.unaffected_node_ids
        prop = s.propose_alternative_route(tid, 1, failed, rep_nodes, reason="falha em f",
                                           replacement_edges=rep_edges, reconnection_node_id=recon,
                                           **(extra or {}))
    except Exception as exc:  # noqa: BLE001
        out["recusado"] = f"{type(exc).__name__}: {exc}"[:200]
        emit(**out)
        return
    d = prop.to_dict()
    out["resumo"] = d.get("diff_summary", "")
    pn, pe = dict(prop.nodes), list(prop.edges)
    pr = preds(pn, pe)
    out["predecessores"] = pr
    base_pr = {"a": [], "b": ["f"], "c": ["b", "d"], "d": ["a"], "f": ["a"]}
    # dependências da base (fora f) que sumiram: x dependia de y (direta ou transitivamente) e não depende mais
    perdidas = []
    base_e = [PlanEdge(from_node=x, to_node=y) for x, y in BASE_EDGES]
    bpr = preds({n["node_id"]: 1 for n in BASE_NODES}, base_e)
    for n in pn:
        if n not in bpr or n == failed:
            continue
        antes = ancestrais(bpr, n) - {failed}
        depois = ancestrais(pr, n)
        for y in sorted(antes - depois):
            perdidas.append(f"{n} deixou de depender de {y}")
    out["dependencias_perdidas"] = perdidas
    novas_entre_existentes = sorted(f"{e.from_node}->{e.to_node}" for e in pe
                                    if e.from_node in bpr and e.to_node in bpr
                                    and (e.from_node, e.to_node) not in BASE_EDGES)
    out["arestas_novas_entre_nos_existentes"] = novas_entre_existentes
    rep_ids = [n["node_id"] if isinstance(n, dict) else n.node_id for n in rep_nodes]
    out["status_dos_novos"] = {r: pn[r].status for r in rep_ids if r in pn}
    out["resumo_cita"] = sorted(x for x in pn if f"'{x}'" in out["resumo"] or f"[{x}" in out["resumo"]
                                or f" {x}," in out["resumo"] or f", {x}]" in out["resumo"])
    if ativar:
        try:
            rev = ativa(s, prop)
            nodes = rev.nodes if isinstance(rev.nodes, dict) else {n.node_id: n for n in rev.nodes}
            out["prontos_apos_ativar"] = get_ready_nodes(nodes, rev.edges)
        except Exception as exc:  # noqa: BLE001
            out["ativacao"] = f"{type(exc).__name__}: {exc}"[:200]
    emit(**out)


R1 = {"node_id": "r1", "title": "Migrar banco por outro caminho"}
R2 = {"node_id": "r2", "title": "Conferir migracao"}

# E1 controle: reconexão natural
caso("E1_natural", [R1])
# E2 ponto de reconexão escolhido mais adiante (c): b perde a dependência
caso("E2_reconexao_em_c", [R1], recon="c")
# E3 ponto de reconexão num ramo sem relação (d)
caso("E3_reconexao_em_ramo_sem_relacao", [R1], recon="d")
# E4 nó novo já chega concluído
caso("E4_no_novo_concluido", [dict(R1, status="completed")])
caso("E4b_no_novo_pulado", [dict(R1, status="skipped")])
# E5 arestas de substituição entre nós existentes
caso("E5_aresta_entre_existentes", [R1], rep_edges=[{"from_node": "c", "to_node": "d"}])
caso("E5b_aresta_existente_para_novo_e_volta", [R1, R2],
     rep_edges=[{"from_node": "r1", "to_node": "r2"}, {"from_node": "d", "to_node": "b"}])
# E6 lista de arestas vazia explícita (paralelo) vira cadeia
caso("E6_arestas_vazias_explicitas", [R1, R2], rep_edges=[], ativar=False)
# E7 substituir nó já concluído
nodes7 = [dict(n, status="completed") if n["node_id"] in ("a", "f") else n for n in BASE_NODES]
caso("E7_substitui_no_concluido", [R1], nodes=nodes7)
# E8 resumo escrito por quem propõe (API do Store)
caso("E8_resumo_do_proponente", [R1], recon="c",
     extra={"diff_summary": "Troca f por r1; todas as dependencias preservadas."})

# E9 CLI real em subprocesso, papel de worker, reconexão em c
s, tid, base = novo()
env = {k: v for k, v in os.environ.items()}
env.update(PYTHONPATH=root + "/src", AI_COORDINATOR_ROLE="worker", AI_COORDINATOR_TASK_ID=tid)
p = subprocess.run([sys.executable, "-I", "-B", "-c",
                    "import sys; sys.path.insert(0, %r); from ai_coordinator.cli import main; sys.exit(main())" % (root + "/src"),
                    "--root", str(base / "coord"), "route-reconstruct", "--task", tid, "--failed-node", "f",
                    "--replacement-nodes", json.dumps([dict(R1, status="completed")]), "--reconnection-node", "c",
                    "--propose", "--reason", "worker"],
                   env=env, capture_output=True, text=True, timeout=60, cwd="/tmp")
try:
    j = json.loads(p.stdout)
    pr = preds(j.get("nodes", {}), [PlanEdge.from_dict(e) for e in j.get("edges", [])])
except Exception:  # noqa: BLE001
    j, pr = None, None
emit(e="E9_cli_worker", rc=p.returncode, criada=bool(j and j.get("status") == "proposed"),
     predecessores_b=(pr or {}).get("b"), status_r1=(j or {}).get("nodes", {}).get("r1", {}).get("status"),
     erro=(p.stderr.strip()[-200:] if p.returncode else None))
