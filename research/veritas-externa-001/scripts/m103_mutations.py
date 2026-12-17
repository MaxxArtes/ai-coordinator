"""Mutações de P-E103. Uso: python3 -I -B m103_mutations.py <arvore_com_patch> <saida.txt>"""
import sys, shutil, subprocess, tempfile, pathlib, os, resource
tree, out = pathlib.Path(sys.argv[1]), sys.argv[2]
CL = "src/ai_coordinator/cli.py"
M = [
 ("M1 sem conferência de links", CL, "    _e103_check_destination(path, task.get('project'))\n    path.parent.mkdir(parents=True, exist_ok=True)\n    _e103_check_destination(path, task.get('project'))\n", "    path.parent.mkdir(parents=True, exist_ok=True)\n"),
 ("M2 confere só a pasta-mãe imediata", CL, "    for anc in path.parents:", "    for anc in [path.parent]:"),
 ("M3 volta a escrever seguindo o link", CL, "    _e103_write_replace(path, body)", "    path.write_text(body, encoding='utf-8')"),
 ("M4 a raiz do projeto também é recusada se for link (equivalente: o Store grava o projeto já resolvido)", CL, " and anc != r for r in roots)", " for r in roots)"),
 ("M5 caracteres contados antes da limpeza", CL, "'characters': len(body)}", "'characters': len(text)}"),
 ("M6 sem a conferência antes de criar as pastas", CL, "    _e103_check_destination(path, task.get('project'))\n    path.parent.mkdir(parents=True, exist_ok=True)\n", "    path.parent.mkdir(parents=True, exist_ok=True)\n"),
 ("M7 sem a conferência depois de criar as pastas (defesa contra troca durante a escrita; sem teste determinístico)", CL, "    path.parent.mkdir(parents=True, exist_ok=True)\n    _e103_check_destination(path, task.get('project'))\n", "    path.parent.mkdir(parents=True, exist_ok=True)\n"),
]
lines, killed = [], 0
for name, rel, a, b in M:
    src = (tree / rel).read_text()
    n = src.count(a)
    if n < 1:
        lines.append(f"{name}: ERRO alvo encontrado {n} vezes"); continue
    d = pathlib.Path(tempfile.mkdtemp(prefix="m103_"))
    shutil.copytree(tree, d / "t")
    (d / "t" / rel).write_text(src.replace(a, b))
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(d / "t" / "src"), PATH="/usr/bin:/bin")
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", "tests/test_e103_export_symlink.py"],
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
