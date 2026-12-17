"""Mutações de P-M98. Uso: python3 -I -B m98_mutations.py <arvore_com_patch> <saida.txt>"""
import sys, shutil, subprocess, tempfile, pathlib, os
tree, out = pathlib.Path(sys.argv[1]), sys.argv[2]
TEL = "src/ai_coordinator/telemetry.py"
SYN = "src/ai_coordinator/synthetic_benchmark.py"
BAS = "src/ai_coordinator/baseline_runner.py"
M = [
 ("M1 aceita NaN", TEL, 'if f != f or f in (float("inf"), float("-inf")) or f < 0.0:', 'if f in (float("inf"), float("-inf")) or f < 0.0:'),
 ("M2 aceita negativo", TEL, 'or f in (float("inf"), float("-inf")) or f < 0.0:', 'or f in (float("inf"), float("-inf")):'),
 ("M3 aceita infinito", TEL, 'if f != f or f in (float("inf"), float("-inf")) or f < 0.0:', 'if f != f or f < 0.0:'),
 ("M4 custo inválido mantém proveniência", TEL, '            tot_c = None\n            object.__setattr__(self, "provenance", MetricProvenance.UNKNOWN)', '            tot_c = None'),
 ("M5 custo inválido mantém total", TEL, '        if not all_ok:\n            tot_c = None\n', '        if not all_ok:\n'),
 ("M6 ignora componente de entrada", TEL, 'all_ok = ok_in and ok_out', 'all_ok = ok_out'),
 ("M7 duração inválida segue medida", TEL, '            tot = 0.0\n            lat_prov = MetricProvenance.UNKNOWN', '            tot = 0.0'),
 ("M8 durações parciais voltam ao max(0)", TEL, 'ttft, _ = _m98_metric(self.ttft_ms)', 'ttft = None if self.ttft_ms is None else max(0.0, float(self.ttft_ms))'),
 ("M9 total de tokens declarado prevalece", TEL, '            tot_t = max(tot_t, (in_t or 0) + (out_t or 0))', '            pass'),
 ("M10 run_task sem normalizar a saída", SYN, 'json.dumps(_normalize_json_structure(actual_output or {}))', 'json.dumps(actual_output or {})'),
 ("M11 baseline sem default=str", BAS, 'json.dumps(actual_output or {}, default=str)', 'json.dumps(actual_output or {})'),
]
lines, killed = [], 0
for name, rel, a, b in M:
    src = (tree / rel).read_text()
    if src.count(a) != 1:
        lines.append(f"{name}: ERRO alvo encontrado {src.count(a)} vezes"); continue
    d = pathlib.Path(tempfile.mkdtemp(prefix="m98_"))
    shutil.copytree(tree, d / "t")
    (d / "t" / rel).write_text(src.replace(a, b))
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(d / "t" / "src"), PATH="/usr/bin:/bin")
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_m98_telemetry_metrics.py"],
                       cwd=d / "t", env=env, capture_output=True, text=True, timeout=300)
    last = (r.stdout.strip().splitlines() or ["?"])[-1]
    k = r.returncode != 0
    killed += k
    lines.append(f"{name}: {'MORTA' if k else 'SOBREVIVEU'} ({last})")
    shutil.rmtree(d)
lines.append(f"total: {killed}/{len(M)} mortas")
open(out, "w").write("\n".join(lines) + "\n")
print("\n".join(lines))
