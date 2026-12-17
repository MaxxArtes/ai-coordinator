"""Mutações de P-U101. Uso: python3 -I -B m101_mutations.py <arvore_com_patch> <saida.txt>"""
import sys, shutil, subprocess, tempfile, pathlib, os, resource
tree, out = pathlib.Path(sys.argv[1]), sys.argv[2]
RT = "src/ai_coordinator/runtime.py"
CL = "src/ai_coordinator/cli.py"
M = [
 ("M1 bool volta a contar", RT, " and not isinstance(value, bool) and math", " and math"),
 ("M2 NaN e infinito voltam a contar", RT, " and math.isfinite(value) and value >= 0", " and value >= 0"),
 ("M3 negativo volta a contar", RT, " and math.isfinite(value) and value >= 0", " and math.isfinite(value)"),
 ("M4 usage sem limpeza", RT, "    return _u101_clean(_u101_usage_raw(client, stdout))", "    return _u101_usage_raw(client, stdout)"),
 ("M5 limpeza ignora cost", RT, '(key == "cost" or key.endswith("tokens")', '(key.endswith("tokens")'),
 ("M6 limpeza ignora tokens", RT, '(key == "cost" or key.endswith("tokens")', '(key == "cost"'),
 ("M7 agregado sem validação", RT, "if _u101_valid(v.get(key))]", "if isinstance(v.get(key),(int,float))]"),
 ("M8 JSON aceita NaN e Infinity", RT, "parse_constant=_u101_reject_constant,", ""),
 ("M9 JSON aceita chave repetida", RT, ",object_pairs_hook=_u101_pairs", ""),
 ("M10 relatório aceita custo inválido", CL, '        if runtime._u101_valid(usage_data.get("cost")):', '        if isinstance(usage_data.get("cost"), (int, float)):'),
 ("M11 relatório aceita tempo inválido", CL, '        if runtime._u101_valid(row.get("elapsed_seconds")):', '        if isinstance(row.get("elapsed_seconds"), (int, float)):'),
 ("M12 relatório aceita tokens inválidos", CL, '        if runtime._u101_valid(usage_data.get("total_tokens")):', '        if isinstance(usage_data.get("total_tokens"), (int, float)):'),
]
lines, killed = [], 0
for name, rel, a, b in M:
    src = (tree / rel).read_text()
    n = src.count(a)
    if n < 1:
        lines.append(f"{name}: ERRO alvo encontrado {n} vezes"); continue
    d = pathlib.Path(tempfile.mkdtemp(prefix="m101_"))
    shutil.copytree(tree, d / "t")
    (d / "t" / rel).write_text(src.replace(a, b))
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(d / "t" / "src"), PATH="/usr/bin:/bin")
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", "tests/test_u101_worker_usage.py"],
                           cwd=d / "t", env=env, capture_output=True, text=True, timeout=60,
                           preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_AS, (2 << 30, 2 << 30)))
        last = (r.stdout.strip().splitlines() or ["?"])[-1]
        k = r.returncode != 0
    except subprocess.TimeoutExpired:
        last, k = "tempo esgotado (laço infinito)", True
    killed += k
    lines.append(f"{name}: {'MORTA' if k else 'SOBREVIVEU'} ({last})")
    shutil.rmtree(d)
lines.append(f"total: {killed}/{len(M)} mortas")
open(out, "w").write("\n".join(lines) + "\n")
print("\n".join(lines))
