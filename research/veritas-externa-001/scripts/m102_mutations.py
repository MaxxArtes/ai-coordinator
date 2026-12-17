"""Mutações de P-N102. Uso: python3 -I -B m102_mutations.py <arvore_com_patch> <saida.txt>"""
import sys, shutil, subprocess, tempfile, pathlib, os, resource
tree, out = pathlib.Path(sys.argv[1]), sys.argv[2]
KM = "src/ai_coordinator/knowledge_migration.py"
M = [
 ("M1 decisão volta a usar só o que o supervisor lê", KM, 'if glob["vanish_ratio"] > max_vanish_ratio', 'if inv["vanish_ratio"] > max_vanish_ratio'),
 ("M2 NaN e infinito voltam a passar (equivalente: a faixa 0 a 1 já recusa)", KM, "or not math.isfinite(max_vanish_ratio) ", ""),
 ("M3 booleano volta a passar", KM, "if isinstance(max_vanish_ratio, bool) or not", "if not"),
 ("M4 limite acima de 1 volta a passar", KM, "0.0 <= max_vanish_ratio <= 1.0", "0.0 <= max_vanish_ratio"),
 ("M5 limite negativo volta a passar", KM, "0.0 <= max_vanish_ratio <= 1.0", "max_vanish_ratio <= 1.0"),
 ("M6 contagem global ignora privadas do humano", KM, '"SELECT * FROM knowledge_entries WHERE state NOT IN (?,?,?) ORDER BY created_at, id"', '"SELECT * FROM knowledge_entries WHERE visibility != \'private_human\' AND state NOT IN (?,?,?) ORDER BY created_at, id"'),
 ("M7 conta qualquer evidência como sumida", KM, 'if rec["evidence_level"] in KnowledgeTrust.TRUSTED_EVIDENCE and \\\n                    self.core', 'if True and \\\n                    self.core'),
 ("M8 limite inclusivo vira estrito", KM, 'if glob["vanish_ratio"] > max_vanish_ratio', 'if glob["vanish_ratio"] >= max_vanish_ratio'),
 ("M9 registro grava a conta legível", KM, '"vanish_ratio": glob["vanish_ratio"], "would_vanish": glob["would_vanish"],', '"vanish_ratio": inv["vanish_ratio"], "would_vanish": len(inv["would_vanish"]),'),
 ("M10 servidas contam rascunho especulativo como sumido", KM, "            if rec[\"nature\"] == KnowledgeNature.SPECULATIVE_DRAFT:\n                continue\n            served += 1\n            if rec[\"evidence_level\"]", "            served += 1\n            if rec[\"evidence_level\"]"),
]
lines, killed = [], 0
for name, rel, a, b in M:
    src = (tree / rel).read_text()
    n = src.count(a)
    if n < 1:
        lines.append(f"{name}: ERRO alvo encontrado {n} vezes"); continue
    d = pathlib.Path(tempfile.mkdtemp(prefix="m102_"))
    shutil.copytree(tree, d / "t")
    (d / "t" / rel).write_text(src.replace(a, b))
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(d / "t" / "src"), PATH="/usr/bin:/bin")
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", "tests/test_n102_knowledge_switch.py"],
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
