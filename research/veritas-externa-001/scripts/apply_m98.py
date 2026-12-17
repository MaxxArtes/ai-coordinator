"""Aplica P-M98 (métricas de telemetria inválidas não viram zero medido) em uma árvore.
Uso: python3 -I -B apply_m98.py <arvore>"""
import sys, pathlib
root = pathlib.Path(sys.argv[1]) / "src/ai_coordinator"

def sub(path, old, new):
    s = path.read_text()
    n = s.count(old)
    if n != 1:
        raise SystemExit(f"{path.name}: trecho encontrado {n} vezes")
    path.write_text(s.replace(old, new))

tel = root / "telemetry.py"
# 1. Helper perto do topo: depois da primeira classe de dados (antes de TokenMetrics)
sub(tel, "@dataclass(frozen=True)\nclass TokenMetrics:",
'''def _m98_metric(value):
    """P-M98: devolve (valor, valido). NaN, infinito e negativo não são medições; viram None."""
    if value is None:
        return None, True
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None, False
    if f != f or f in (float("inf"), float("-inf")) or f < 0.0:
        return None, False
    return f, True


@dataclass(frozen=True)
class TokenMetrics:''')
# 2. TokenMetrics: total explícito nunca menor que entrada + saída
sub(tel, '''        tot_t = self.total_tokens
        if tot_t is not None:
            tot_t = max(0, int(tot_t))
        elif in_t is not None or out_t is not None:''',
'''        tot_t = self.total_tokens
        if tot_t is not None:
            tot_t = max(0, int(tot_t))
            # P-M98: um total declarado não pode esconder as partes medidas.
            tot_t = max(tot_t, (in_t or 0) + (out_t or 0))
        elif in_t is not None or out_t is not None:''')
# 3. LatencyMetrics: duração inválida fica marcada como desconhecida
sub(tel, '''        tot = max(0.0, float(self.total_duration_ms))
        ttft = None if self.ttft_ms is None else max(0.0, float(self.ttft_ms))
        gen = None if self.generation_duration_ms is None else max(0.0, float(self.generation_duration_ms))
        tool = None if self.tool_duration_ms is None else max(0.0, float(self.tool_duration_ms))
        superv = None if self.supervisor_overhead_ms is None else max(0.0, float(self.supervisor_overhead_ms))
''',
'''        # P-M98: NaN, infinito ou negativo não viram 0 medido. O total fica 0.0 (coluna NOT NULL)
        # com proveniência UNKNOWN, e o oráculo de eficiência recusa aprovar.
        tot, tot_ok = _m98_metric(self.total_duration_ms)
        if not tot_ok:
            tot = 0.0
            lat_prov = MetricProvenance.UNKNOWN
        elif tot is None:
            tot = 0.0
        ttft, _ = _m98_metric(self.ttft_ms)
        gen, _ = _m98_metric(self.generation_duration_ms)
        tool, _ = _m98_metric(self.tool_duration_ms)
        superv, _ = _m98_metric(self.supervisor_overhead_ms)
''')
# 4. CostMetrics: componente ou total inválido derruba a proveniência para UNKNOWN
sub(tel, '''        MetricProvenance.validate(self.provenance)
        in_c = None if self.input_cost_usd is None else max(0.0, float(self.input_cost_usd))
        out_c = None if self.output_cost_usd is None else max(0.0, float(self.output_cost_usd))
        read_c = None if self.cache_read_cost_usd is None else max(0.0, float(self.cache_read_cost_usd))
        creat_c = None if self.cache_creation_cost_usd is None else max(0.0, float(self.cache_creation_cost_usd))

        tot_c = self.total_cost_usd
        if tot_c is not None:
            tot_c = max(0.0, float(tot_c))
        else:
            components = [c for c in (in_c, out_c, read_c, creat_c) if c is not None]
            tot_c = sum(components) if components else None
''',
'''        MetricProvenance.validate(self.provenance)
        # P-M98: custo NaN, infinito ou negativo não é medição; vira None e a proveniência UNKNOWN.
        in_c, ok_in = _m98_metric(self.input_cost_usd)
        out_c, ok_out = _m98_metric(self.output_cost_usd)
        read_c, ok_read = _m98_metric(self.cache_read_cost_usd)
        creat_c, ok_creat = _m98_metric(self.cache_creation_cost_usd)
        tot_c, ok_tot = _m98_metric(self.total_cost_usd)
        all_ok = ok_in and ok_out and ok_read and ok_creat and ok_tot
        if all_ok and tot_c is None:
            components = [c for c in (in_c, out_c, read_c, creat_c) if c is not None]
            tot_c = sum(components) if components else None
        if not all_ok:
            tot_c = None
            object.__setattr__(self, "provenance", MetricProvenance.UNKNOWN)
''')
s = tel.read_text()
# a linha original reescreve a proveniência no fim; precisa respeitar a troca acima
old_tail = '''        object.__setattr__(self, "total_cost_usd", tot_c)
        object.__setattr__(self, "provenance", self.provenance)'''
if s.count(old_tail) != 1:
    raise SystemExit("telemetry.py: final de CostMetrics não encontrado")

syn = root / "synthetic_benchmark.py"
sub(syn, "        output_tokens = len(json.dumps(actual_output or {})) // 4",
         "        # P-M98: saída que não é JSON (set, bytes, objeto) não derruba a execução\n"
         "        output_tokens = len(json.dumps(_normalize_json_structure(actual_output or {}))) // 4")
bas = root / "baseline_runner.py"
sub(bas, "                out_tokens = len(json.dumps(actual_output or {})) // 4",
         "                # P-M98: saída que não é JSON não derruba a medição\n"
         "                out_tokens = len(json.dumps(actual_output or {}, default=str)) // 4")
print("P-M98 aplicado em", sys.argv[1])
