"""DUET-099 / P-G99: revisões de plano não podem perder passos em silêncio nem gravar plano inválido."""
import os
import time

import pytest

from ai_coordinator.dag import (validate_dag, get_ready_nodes, PlanNode, PlanEdge,
                                CycleDetectedError, DagValidationError)
from ai_coordinator.storage import Store


@pytest.fixture
def store_task(tmp_path, monkeypatch):
    monkeypatch.setenv("AI_COORDINATOR_ROLE", "coordinator")
    proj = tmp_path / "proj"
    proj.mkdir()
    s = Store(tmp_path / "root")
    t = s.new(project=str(proj), goal="g99", mirror=False)
    return s, t["id"]


def test_01_id_repetido_na_revisao_e_recusado(store_task):
    s, tid = store_task
    s.create_plan_revision(tid, nodes=[{"node_id": "a", "title": "A"}], edges=[], summary="base")
    with pytest.raises(DagValidationError):
        s.create_plan_revision(tid, nodes=[{"node_id": "a", "title": "Fazer backup"}, {"node_id": "b", "title": "Migrar"},
                                           {"node_id": "a", "title": "Pular backup", "status": "completed"}],
                               edges=[{"from_node": "a", "to_node": "b"}], summary="dup")
    assert s.get_plan_revision(tid).revision == 1


def test_02_id_repetido_na_proposta_e_recusado(store_task):
    s, tid = store_task
    s.create_plan_revision(tid, nodes=[{"node_id": "a", "title": "A"}], edges=[], summary="base")
    with pytest.raises(DagValidationError):
        s.propose_trajectory(tid, base_revision=1,
                             proposed_nodes=[{"node_id": "a", "title": "A"}, {"node_id": "x", "title": "Testar"},
                                             {"node_id": "x", "title": "Publicar", "status": "completed"}],
                             proposed_edges=[{"from_node": "a", "to_node": "x"}], reason="dup")


def test_03_chave_diferente_do_node_id_e_recusada(store_task):
    s, tid = store_task
    with pytest.raises(DagValidationError):
        s.create_plan_revision(tid, nodes={"a": {"node_id": "zzz", "title": "A"}, "b": {"node_id": "b", "title": "B"}},
                               edges=[{"from_node": "a", "to_node": "b"}], summary="chave")


def test_04_controle_dicionario_sem_node_id_usa_a_chave(store_task):
    s, tid = store_task
    s.create_plan_revision(tid, nodes={"a": {"title": "A"}, "b": {"title": "B"}},
                           edges=[{"from_node": "a", "to_node": "b"}], summary="ok")
    g = s.get_plan_revision(tid)
    validate_dag(g.nodes, g.edges)
    assert get_ready_nodes(g.nodes, g.edges) == ["a"]


@pytest.mark.parametrize("status", ["Pending", "feito", "done"])
def test_05_status_invalido_e_recusado(store_task, status):
    s, tid = store_task
    with pytest.raises(DagValidationError):
        s.create_plan_revision(tid, nodes=[{"node_id": "a", "title": "A", "status": status}], edges=[], summary="st")


def test_06_titulo_vazio_e_recusado(store_task):
    s, tid = store_task
    with pytest.raises(DagValidationError):
        s.create_plan_revision(tid, nodes=[{"node_id": "a", "title": ""}], edges=[], summary="tit")


def _chain(n, cycle):
    nodes = {f"n{i:05d}": PlanNode(node_id=f"n{i:05d}", title="t") for i in range(n)}
    edges = [PlanEdge(f"n{i:05d}", f"n{i+1:05d}") for i in range(n - 1)]
    if cycle:
        edges.append(PlanEdge(f"n{n-1:05d}", "n00000"))
    return nodes, edges


@pytest.mark.parametrize("n", [1200, 5000])
def test_07_ciclo_longo_vira_erro_de_ciclo(n):
    nodes, edges = _chain(n, True)
    with pytest.raises(CycleDetectedError) as exc:
        validate_dag(nodes, edges)
    assert "->" in str(exc.value)


def _cycle_msg(keys, pairs):
    nodes = {k: PlanNode(node_id=k, title=k) for k in keys}
    with pytest.raises(CycleDetectedError) as exc:
        validate_dag(nodes, [PlanEdge(a, b) for a, b in pairs])
    return str(exc.value)


def test_08_controle_ciclo_curto_traz_o_caminho_exato():
    assert _cycle_msg("abc", [("a", "b"), ("b", "c"), ("c", "a")]) == "Ciclo detectado na DAG: a -> b -> c -> a"


def test_09_controle_cadeia_longa_sem_ciclo():
    nodes, edges = _chain(3000, False)
    order = validate_dag(nodes, edges)
    assert order == sorted(nodes)


def test_10_controle_ordem_topologica_estavel():
    nodes = {k: PlanNode(node_id=k, title=k) for k in ("r1", "r2", "x", "y")}
    edges = [PlanEdge("r1", "x"), PlanEdge("r2", "y"), PlanEdge("x", "y")]
    order = validate_dag(nodes, edges)
    assert order.index("r1") < order.index("x") < order.index("y")
    assert order.index("r2") < order.index("y")


def test_11_muitas_raizes_em_tempo_linear():
    nodes = {f"n{i}": PlanNode(node_id=f"n{i}", title="t") for i in range(200000)}
    t0 = time.perf_counter()
    validate_dag(nodes, [])
    assert time.perf_counter() - t0 < 2.0


def test_12_controle_revisao_valida_segue_aceita(store_task):
    s, tid = store_task
    s.create_plan_revision(tid, nodes=[{"node_id": "a", "title": "A", "status": "completed"}, {"node_id": "b", "title": "B"}],
                           edges=[{"from_node": "a", "to_node": "b"}], summary="ok")
    g = s.get_plan_revision(tid)
    assert get_ready_nodes(g.nodes, g.edges) == ["b"]


def test_13_ciclo_fora_do_ponto_de_partida():
    assert _cycle_msg(["s", "x", "y"], [("s", "x"), ("x", "y"), ("y", "x")]) == "Ciclo detectado na DAG: x -> y -> x"


def test_14_caminho_ja_fechado_nao_vira_ciclo_falso():
    pairs = [("a", "b"), ("a", "c"), ("b", "d"), ("c", "d"), ("c", "b"), ("x", "y"), ("y", "x")]
    assert _cycle_msg(["a", "b", "c", "d", "x", "y"], pairs) == "Ciclo detectado na DAG: x -> y -> x"
