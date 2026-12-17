"""DUET-098: métricas de telemetria e EfficiencyOracle.
Uso: python3 -I -B e98_telemetry_metrics.py <arvore> <rotulo> <saida.jsonl>
Sem rede, sem chaves; só objetos em memória."""
import json, sys, os, math
tree, label, out = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, os.path.join(tree, "src"))
from ai_coordinator.synthetic_benchmark import EfficiencyOracle, SyntheticTaskDefinition, SyntheticBenchmarkRunner
from ai_coordinator.telemetry import (CognitiveTelemetryRecord, TokenMetrics, CostMetrics,
                                      LatencyMetrics, MetricProvenance as P)
rows = []
def emit(**k):
    k["arvore"] = label; rows.append(k)
def show(v):
    if v is None: return None
    if isinstance(v, float) and not math.isfinite(v): return repr(v)
    return v
TASK = SyntheticTaskDefinition(task_id="t98", suite="s98", task_type="calc", description="d", seed=1,
    version="1", input_payload={"x": 1}, expected_output={"y": 2}, expected_hash="h",
    budget_limit_tokens=2500, budget_limit_cost_usd=0.01, max_duration_ms=1000.0)
GOOD_TOK = dict(input_tokens=100, output_tokens=100, provenance=P.MEASURED)
GOOD_COST = dict(total_cost_usd=0.001, provenance=P.MEASURED)
GOOD_LAT = dict(total_duration_ms=50.0, latency_provenance=P.MEASURED)
def judge(tok, cost, lat):
    rec = CognitiveTelemetryRecord(task_id="t98", provider="synthetic", model_name="m",
        tokens=TokenMetrics(**tok), cost=CostMetrics(**cost), latencies=LatencyMetrics(**lat))
    r = EfficiencyOracle.evaluate(rec, TASK)
    return rec, r
VALS = {"nan": float("nan"), "menos_inf": float("-inf"), "negativo_5": -5.0, "mais_inf": float("inf"), "acima_do_teto": 5.0}
# R1: custo total inválido
for name, v in VALS.items():
    try:
        rec, r = judge(GOOD_TOK, dict(total_cost_usd=v, provenance=P.MEASURED), GOOD_LAT)
        emit(caso="R1_custo_total", valor=name, guardado=show(rec.cost.total_cost_usd), proveniencia=rec.cost.provenance,
             cost_ok=r[2], efficiency_success=r[0])
    except Exception as e:
        emit(caso="R1_custo_total", valor=name, excecao=type(e).__name__)
# R1b: componente de custo inválido, total derivado
for name, v in VALS.items():
    try:
        rec, r = judge(GOOD_TOK, dict(input_cost_usd=v, output_cost_usd=0.001, provenance=P.MEASURED), GOOD_LAT)
        emit(caso="R1_custo_componente", valor=name, guardado=show(rec.cost.total_cost_usd), proveniencia=rec.cost.provenance,
             cost_ok=r[2], efficiency_success=r[0])
    except Exception as e:
        emit(caso="R1_custo_componente", valor=name, excecao=type(e).__name__)
# R1c: duração inválida
for name, v in {**VALS, "acima_do_teto": 5000.0}.items():
    try:
        rec, r = judge(GOOD_TOK, GOOD_COST, dict(total_duration_ms=v, latency_provenance=P.MEASURED))
        emit(caso="R1_duracao", valor=name, guardado=show(rec.latencies.total_duration_ms),
             proveniencia=rec.latencies.latency_provenance, duracao_ok=r.budget_latency_compliant, efficiency_success=r[0])
    except Exception as e:
        emit(caso="R1_duracao", valor=name, excecao=type(e).__name__)
# R1d: NaN vindo de JSON (json.loads aceita o literal NaN)
try:
    c = CostMetrics.from_dict(json.loads('{"total_cost_usd": NaN, "provenance": "measured"}'))
    emit(caso="R1_json_nan", guardado=show(c.total_cost_usd), proveniencia=c.provenance)
except Exception as e:
    emit(caso="R1_json_nan", excecao=type(e).__name__)
# R2: total de tokens explícito menor que as partes
for name, tok in {"total_10_partes_1M": dict(input_tokens=500000, output_tokens=500000, total_tokens=10, provenance=P.MEASURED),
                  "total_negativo": dict(input_tokens=3000, output_tokens=0, total_tokens=-1, provenance=P.MEASURED),
                  "controle_total_coerente": dict(input_tokens=500000, output_tokens=500000, total_tokens=1000000, provenance=P.MEASURED),
                  "controle_sem_total": dict(input_tokens=100, output_tokens=100, provenance=P.MEASURED)}.items():
    try:
        rec, r = judge(tok, GOOD_COST, GOOD_LAT)
        emit(caso="R2_tokens", variante=name, total_guardado=rec.tokens.total_tokens, tokens_ok=r[1], efficiency_success=r[0])
    except Exception as e:
        emit(caso="R2_tokens", variante=name, excecao=type(e).__name__)
# R3: saída do candidato que não é JSON
class Obj: pass
for name, outv in {"set": {1, 2}, "bytes": b"abc", "objeto": Obj(), "tupla_controle": (1, 2), "dict_controle": {"y": 2}}.items():
    try:
        rep = SyntheticBenchmarkRunner().run_task(TASK, lambda p, o=outv: o)
        emit(caso="R3_saida_nao_json", saida=name, terminou=True, functional_success=getattr(rep, "functional_success", None),
             tokens_saida=rep.observed_tokens.output_tokens)
    except Exception as e:
        emit(caso="R3_saida_nao_json", saida=name, terminou=False, excecao=type(e).__name__)
with open(out, "a") as f:
    for r in rows: f.write(json.dumps(r, ensure_ascii=False) + "\n")
print(label, len(rows))
