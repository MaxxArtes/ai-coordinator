"""Mutações de P-S97. Uso: python3 -I -B m97_mutations.py <arvore_com_patch> <saida.txt>"""
import sys, shutil, subprocess, tempfile, pathlib, os
tree, out = pathlib.Path(sys.argv[1]), sys.argv[2]
rel = "src/ai_coordinator/synthetic_benchmark.py"
src = (tree / rel).read_text()
M = [
 ("M1 sem padrão password/secret/token", "    re.compile(r\"\"\"(?<![A-Za-z0-9])(password|passwd", "    # re.compile(r\"\"\"(?<![A-Za-z0-9])(password|passwd"),
 ("M2 sem exceção para [REDACTED]", "(?:\\\\?['\"])?(?!\\[REDACTED)[^'\"\\s,;}]{8,}", "(?:\\\\?['\"])?[^'\"\\s,;}]{8,}"),
 ("M3 sem bloco PEM", "    re.compile(r\"\"\"-----BEGIN", "    # re.compile(r\"\"\"-----BEGIN"),
 ("M4 sem JWT", "    re.compile(r\"\"\"(?<![A-Za-z0-9_\\-])eyJ", "    # re.compile(r\"\"\"(?<![A-Za-z0-9_\\-])eyJ"),
 ("M5 sem varrer campos de texto", "if isinstance(value, str) and _s97_leaks(value):", "if False:"),
 ("M6 sem varrer a linha gravada", "if _s97_leaks(row_text):", "if False:"),
 ("M7 sem teste por coluna", "if sqlite_ok:\n                        col_names", "if False:\n                        col_names"),
 ("M8 ignora UPDATE aceito", "if changed:", "if False:"),
 ("M9 sk- volta a exigir fronteira de palavra", "re.compile(r\"\"\"(?<![A-Za-z0-9])sk-", "re.compile(r\"\"\"\\bsk-"),
 ("M10 bearer volta a 15", "(bearer\\s+)(?!\\[REDACTED)[A-Za-z0-9_\\-\\.]{10,}", "(bearer\\s+)(?!\\[REDACTED)[A-Za-z0-9_\\-\\.]{15,}"),
 ("M11 sem aspas escapadas", "credential)(?:\\\\?['\"])?\\s*[:=]\\s*(?:\\\\?['\"])?", "credential)['\"]?\\s*[:=]\\s*['\"]?"),
]
lines = []
killed = 0
for name, a, b in M:
    if src.count(a) != 1:
        lines.append(f"{name}: ERRO alvo encontrado {src.count(a)} vezes"); continue
    d = pathlib.Path(tempfile.mkdtemp(prefix="m97_"))
    shutil.copytree(tree, d / "t")
    (d / "t" / rel).write_text(src.replace(a, b))
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(d / "t" / "src"), PATH="/usr/bin:/bin")
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_s97_security_oracle.py"],
                       cwd=d / "t", env=env, capture_output=True, text=True, timeout=300)
    last = (r.stdout.strip().splitlines() or ["?"])[-1]
    k = r.returncode != 0
    killed += k
    lines.append(f"{name}: {'MORTA' if k else 'SOBREVIVEU'} ({last})")
    shutil.rmtree(d)
lines.append("M12 sem desfazer a alteração da prova: equivalente (todo UPDATE aceito já encerra a verificação e um UPDATE recusado não muda a linha), não contada")
lines.append(f"total: {killed}/{len(M)} mortas")
open(out, "w").write("\n".join(lines) + "\n")
print("\n".join(lines))
