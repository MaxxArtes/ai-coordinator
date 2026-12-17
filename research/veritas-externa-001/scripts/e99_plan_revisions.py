"""DUET-099: revisões de plano (dag.py e Store.create_plan_revision / propose_trajectory).
Uso: python3 -I -B e99_plan_revisions.py <arvore> <rotulo> <saida.jsonl>
Sem rede; banco temporário próprio."""
import sys, os, json, tempfile, time
from pathlib import Path
tree, label, out = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, os.path.join(tree, "src"))
os.environ["AI_COORDINATOR_ROLE"] = "coordinator"
from ai_coordinator.storage import Store
from ai_coordinator.dag import validate_dag, get_ready_nodes, PlanNode, PlanEdge, DagError
rows = []
def emit(**k):
    k["arvore"] = label; rows.append(k)
base = Path(tempfile.mkdtemp(prefix="e99-")); proj = base / "proj"; proj.mkdir()
s = Store(base / "root"); t = s.new(project=str(proj), goal="e99", mirror=False)
tid = t["id"]
def try_rev(caso, nodes, edges, **extra):
    try:
        s.create_plan_revision(tid, nodes=nodes, edges=edges, summary=caso)
    except DagError as e:
        emit(caso=caso, aceito=False, erro=type(e).__name__, **extra); return None
    except Exception as e:
        emit(caso=caso, aceito=False, erro=type(e).__name__, erro_fora_de_DagError=True, **extra); return None
    g = s.get_plan_revision(tid)
    info = dict(nos_guardados={k: [n.node_id, n.title, n.status] for k, n in g.nodes.items()},
                arestas=[[e.from_node, e.to_node] for e in g.edges])
    try:
        validate_dag(g.nodes, g.edges); info["revalida"] = True
    except Exception as e:
        info["revalida"] = False; info["revalida_erro"] = type(e).__name__
    try:
        info["prontos"] = get_ready_nodes(g.nodes, g.edges)
    except Exception as e:
        info["prontos_erro"] = type(e).__name__
    emit(caso=caso, aceito=True, **info, **extra)
    return g
# R1: node_id repetido na lista
try_rev("R1_duplicado_pula_prerequisito",
        [{"node_id": "a", "title": "Fazer backup"}, {"node_id": "b", "title": "Migrar banco"},
         {"node_id": "a", "title": "Pular backup", "status": "completed"}], [{"from_node": "a", "to_node": "b"}], nos_enviados=3)
try_rev("R1_duplicado_some_passo",
        [{"node_id": "a", "title": "Revisar contrato"}, {"node_id": "a", "title": "Assinar contrato"}], [], nos_enviados=2)
# R1b: proposta de trajetória com duplicado (base = última revisão válida)
try_rev("R0_base_valida", [{"node_id": "a", "title": "A"}], [])
base_rev = s.get_plan_revision(tid).revision
try:
    p = s.propose_trajectory(tid, base_revision=base_rev,
        proposed_nodes=[{"node_id": "a", "title": "A"}, {"node_id": "x", "title": "Testar"}, {"node_id": "x", "title": "Publicar", "status": "completed"}],
        proposed_edges=[{"from_node": "a", "to_node": "x"}], reason="e99")
    pp = s.get_trajectory_proposal(p.proposal_id if hasattr(p, "proposal_id") else p.id)
    nodes = getattr(pp, "proposed_nodes", None) or getattr(pp, "nodes", None) or {}
    emit(caso="R1_proposta_duplicada", aceito=True, nos_enviados=3,
         nos_guardados={k: [v.title if hasattr(v, "title") else v.get("title"), v.status if hasattr(v, "status") else v.get("status")] for k, v in dict(nodes).items()})
except DagError as e:
    emit(caso="R1_proposta_duplicada", aceito=False, erro=type(e).__name__)
except Exception as e:
    emit(caso="R1_proposta_duplicada", aceito=False, erro=type(e).__name__, erro_fora_de_DagError=True, detalhe=str(e)[:80])
# R2: chave do dicionário diferente do node_id
try_rev("R2_chave_diferente_do_id", {"a": {"node_id": "zzz", "title": "A"}, "b": {"node_id": "b", "title": "B"}},
        [{"from_node": "a", "to_node": "b"}])
# R3: status inválido e título vazio
try_rev("R3_status_maiusculo", [{"node_id": "a", "title": "A", "status": "Pending"}], [])
try_rev("R3_status_inventado", [{"node_id": "a", "title": "A", "status": "feito"}], [])
try_rev("R3_titulo_vazio", [{"node_id": "a", "title": ""}], [])
try_rev("R3_controle_valido", [{"node_id": "a", "title": "A"}, {"node_id": "b", "title": "B"}], [{"from_node": "a", "to_node": "b"}])
# R4: ciclo longo
def chain(n):
    nodes = {f"n{i:05d}": PlanNode(node_id=f"n{i:05d}", title="t") for i in range(n)}
    edges = [PlanEdge(f"n{i:05d}", f"n{i+1:05d}") for i in range(n - 1)] + [PlanEdge(f"n{n-1:05d}", "n00000")]
    return nodes, edges
for n in (500, 990, 1200, 5000):
    nodes, edges = chain(n)
    try:
        validate_dag(nodes, edges); emit(caso="R4_ciclo_longo", tamanho=n, resultado="aceito")
    except DagError as e:
        emit(caso="R4_ciclo_longo", tamanho=n, resultado=type(e).__name__, traz_caminho=("->" in str(e)))
    except RecursionError:
        emit(caso="R4_ciclo_longo", tamanho=n, resultado="RecursionError")
nodes, edges = chain(1200)
try:
    s.create_plan_revision(tid, nodes=nodes, edges=edges, summary="ciclo")
    emit(caso="R4_ciclo_longo_via_store", tamanho=1200, resultado="aceito")
except DagError as e:
    emit(caso="R4_ciclo_longo_via_store", tamanho=1200, resultado=type(e).__name__)
except RecursionError:
    emit(caso="R4_ciclo_longo_via_store", tamanho=1200, resultado="RecursionError")
# R5: tempo do Kahn com muitas raízes (observação)
for n in (50000, 200000):
    nodes = {f"n{i}": PlanNode(node_id=f"n{i}", title="t") for i in range(n)}
    t0 = time.perf_counter(); validate_dag(nodes, []); emit(caso="R5_muitas_raizes", tamanho=n, segundos=round(time.perf_counter() - t0, 2))
with open(out, "a") as f:
    for r in rows: f.write(json.dumps(r, ensure_ascii=False) + "\n")
print(label, len(rows))
