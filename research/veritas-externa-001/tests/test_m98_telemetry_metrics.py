"""DUET-098 / P-M98: métricas de telemetria inválidas não podem virar zero medido.
Sem rede e sem chaves; só objetos em memória."""
import json
import math

import pytest

from ai_coordinator.synthetic_benchmark import EfficiencyOracle, SyntheticTaskDefinition, SyntheticBenchmarkRunner
from ai_coordinator.telemetry import (CognitiveTelemetryRecord, TokenMetrics, CostMetrics,
                                      LatencyMetrics, MetricProvenance as P)

TASK = SyntheticTaskDefinition(task_id="t98", suite="s98", task_type="calc", description="d", seed=1,
    version="1", input_payload={"x": 1}, expected_output={"y": 2}, expected_hash="h",
    budget_limit_tokens=2500, budget_limit_cost_usd=0.01, max_duration_ms=1000.0)


def _judge(tok=None, cost=None, lat=None):
    rec = CognitiveTelemetryRecord(
        task_id="t98", provider="synthetic", model_name="m",
        tokens=TokenMetrics(**(tok or dict(input_tokens=100, output_tokens=100, provenance=P.MEASURED))),
        cost=CostMetrics(**(cost or dict(total_cost_usd=0.001, provenance=P.MEASURED))),
        latencies=LatencyMetrics(**(lat or dict(total_duration_ms=50.0, latency_provenance=P.MEASURED))),
    )
    return rec, EfficiencyOracle.evaluate(rec, TASK)


@pytest.mark.parametrize("valor", [float("nan"), float("-inf"), -5.0])
def test_01_custo_total_invalido_nao_vira_zero_medido(valor):
    rec, r = _judge(cost=dict(total_cost_usd=valor, provenance=P.MEASURED))
    assert rec.cost.total_cost_usd is None
    assert rec.cost.provenance == P.UNKNOWN
    assert r.budget_cost_compliant is False and r.efficiency_success is False


def test_02_custo_infinito_continua_reprovado():
    rec, r = _judge(cost=dict(total_cost_usd=float("inf"), provenance=P.MEASURED))
    assert rec.cost.provenance == P.UNKNOWN
    assert r.efficiency_success is False


@pytest.mark.parametrize("valor", [float("nan"), -0.5])
def test_03_componente_invalido_nao_some_do_total(valor):
    rec, r = _judge(cost=dict(input_cost_usd=valor, output_cost_usd=0.001, provenance=P.MEASURED))
    assert rec.cost.total_cost_usd is None
    assert rec.cost.provenance == P.UNKNOWN
    assert r.efficiency_success is False


def test_04_nan_vindo_de_json_vira_desconhecido():
    c = CostMetrics.from_dict(json.loads('{"total_cost_usd": NaN, "provenance": "measured"}'))
    assert c.total_cost_usd is None and c.provenance == P.UNKNOWN


@pytest.mark.parametrize("valor", [float("nan"), float("-inf"), -5.0])
def test_05_duracao_invalida_vira_desconhecida(valor):
    rec, r = _judge(lat=dict(total_duration_ms=valor, latency_provenance=P.MEASURED))
    assert rec.latencies.total_duration_ms == 0.0
    assert rec.latencies.latency_provenance == P.UNKNOWN
    assert r.budget_latency_compliant is False and r.efficiency_success is False


def test_06_duracoes_parciais_invalidas_viram_none():
    lat = LatencyMetrics(total_duration_ms=10.0, ttft_ms=float("nan"), generation_duration_ms=-1.0,
                         tool_duration_ms=float("inf"), supervisor_overhead_ms=2.0)
    assert lat.ttft_ms is None and lat.generation_duration_ms is None and lat.tool_duration_ms is None
    assert lat.supervisor_overhead_ms == 2.0
    assert lat.latency_provenance == P.MEASURED


def test_07_total_de_tokens_menor_que_as_partes_e_corrigido():
    rec, r = _judge(tok=dict(input_tokens=500000, output_tokens=500000, total_tokens=10, provenance=P.MEASURED))
    assert rec.tokens.total_tokens == 1000000
    assert r.budget_tokens_compliant is False


def test_08_total_de_tokens_negativo_usa_as_partes():
    rec, r = _judge(tok=dict(input_tokens=3000, output_tokens=0, total_tokens=-1, provenance=P.MEASURED))
    assert rec.tokens.total_tokens == 3000
    assert r.budget_tokens_compliant is False


def test_09_total_maior_que_as_partes_e_mantido():
    t = TokenMetrics(input_tokens=100, output_tokens=100, cache_read_tokens=50, total_tokens=400, provenance=P.MEASURED)
    assert t.total_tokens == 400


def test_10_controle_valores_validos_seguem_aprovados():
    rec, r = _judge()
    assert rec.cost.total_cost_usd == pytest.approx(0.001)
    assert rec.cost.provenance == P.MEASURED
    assert rec.tokens.total_tokens == 200
    assert rec.latencies.total_duration_ms == 50.0
    assert r.efficiency_success is True


def test_11_controle_custo_zero_e_medicao_valida():
    c = CostMetrics(total_cost_usd=0.0, provenance=P.MEASURED)
    assert c.total_cost_usd == 0.0 and c.provenance == P.MEASURED


class _Obj:
    pass


@pytest.mark.parametrize("saida", [{1, 2}, b"abc", _Obj()])
def test_12_saida_que_nao_e_json_nao_derruba_run_task(saida):
    rep = SyntheticBenchmarkRunner().run_task(TASK, lambda p: saida)
    assert rep.functional_success is False
    assert rep.observed_tokens.output_tokens is not None


def test_13_saida_que_nao_e_json_nao_derruba_baseline(monkeypatch):
    from ai_coordinator import baseline_runner as br
    monkeypatch.setattr(br.CanonicalSolverRegistry, "get_solver", classmethod(lambda cls, t: (lambda p: {1, 2})))
    rep = br.BaselineRunner().run_baseline(iterations=1)
    assert rep is not None


def test_14_total_declarado_nao_sobrevive_a_componente_invalido():
    c = CostMetrics(input_cost_usd=float("nan"), output_cost_usd=0.001, total_cost_usd=0.002, provenance=P.MEASURED)
    assert c.total_cost_usd is None and c.provenance == P.UNKNOWN
