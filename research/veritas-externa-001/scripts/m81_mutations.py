"""Mutacoes de P-P81. Uso: python3 m81_mutations.py <arvore_com_P-P81> <arquivo_de_teste>"""
import shutil, subprocess, sys, tempfile
from pathlib import Path

tree, test = Path(sys.argv[1]), sys.argv[2]
M = "src/ai_coordinator/mission.py"
S = "src/ai_coordinator/storage.py"
MUT = [
    ("M1 passo sem base", M, 'is_path_allowed(p, plan.allowed_paths, base=task_row["project"])', 'is_path_allowed(p, plan.allowed_paths)'),
    ("M2 base ignorada no ajudante", M, "    if base is not None and not os.path.isabs(raw):\n", "    if False:\n"),
    ("M3 base so no alvo", M, "        allowed_resolved = _resolve_against(allowed, base)", "        allowed_resolved = _resolve_against(allowed, None)"),
    ("M4 base so no plano", M, "    target_resolved = _resolve_against(target_path, base)", "    target_resolved = _resolve_against(target_path, None)"),
    ("M5 raiz volta a bloquear", M, "        prefix = allowed_resolved if allowed_resolved.endswith((os.sep, \"/\")) else allowed_resolved + os.sep\n        if target_resolved.startswith(prefix) or target_resolved.startswith(allowed_resolved.rstrip(\"/\\\\\") + \"/\"):",
     "        if target_resolved.startswith(allowed_resolved + os.sep) or target_resolved.startswith(allowed_resolved + \"/\"):"),
    ("M6 prefixo sem separador", M, "else allowed_resolved + os.sep\n", "else allowed_resolved\n"),
    ("M7 sem realpath", M, "        return os.path.normcase(os.path.realpath(raw))", "        return os.path.normcase(raw)"),
    ("M8 base no lugar do cwd mesmo sem base", M, "    if base is not None and not os.path.isabs(raw):\n        raw = os.path.join(str(base), raw)", "    if not os.path.isabs(raw):\n        raw = os.path.join(str(base or '/'), raw)"),
]
if (tree / S).read_text().count("base=_base") :
    MUT.append(("M9 enfraquecimento sem base", S, "prev.allowed_paths, base=_base)", "prev.allowed_paths)"))
ok = 0
for name, rel, old, new in MUT:
    with tempfile.TemporaryDirectory() as d:
        dst = Path(d) / "t"
        shutil.copytree(tree / "src", dst / "src")
        p = dst / rel
        s = p.read_text()
        if s.count(old) != 1:
            print(f"{name}: PADRAO NAO ENCONTRADO ({s.count(old)})"); continue
        p.write_text(s.replace(old, new))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", test],
                           env={"PATH": "/usr/bin:/bin", "PYTHONPATH": str(dst / "src")},
                           capture_output=True, text=True, cwd=d)
        caught = r.returncode != 0
        ok += caught
        last = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
        print(f"{name}: {'pega' if caught else 'ESCAPA'} ({last})")
print(f"total: {ok}/{len(MUT)} pegas")
