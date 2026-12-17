"""Mutacoes de P-R104 (DUET-104). Uso: python3 -I -B m104_mutations.py <arvore com P-R104 e o teste>"""
import shutil, subprocess, sys, tempfile, os
from pathlib import Path
base = Path(sys.argv[1])
alvo = "src/ai_coordinator/secret_scrub.py"
MUT = [
    ("M1 sem limite antes da palavra-chave", "(?:[a-z0-9]+[_-]){0,8}(?:senha", "(?:[a-z0-9]+[_-])*(?:senha"),
    ("M2 sem limite depois da palavra-chave", "set-cookie)(?:[_-][a-z0-9]+){0,8}", "set-cookie)(?:[_-][a-z0-9]+)*"),
    ("M3 limite antes curto demais (2)", "(?:[a-z0-9]+[_-]){0,8}(?:senha", "(?:[a-z0-9]+[_-]){0,2}(?:senha"),
    ("M4 nada depois da palavra-chave", "set-cookie)(?:[_-][a-z0-9]+){0,8}", "set-cookie)"),
    ("M5 partes de tamanho fixo (ate 8 letras)", "(?:[a-z0-9]+[_-]){0,8}(?:senha", "(?:[a-z0-9]{1,8}[_-]){0,8}(?:senha"),
]
# Nas arvores integradas, o mesmo limite no padrao do meu P-S37 (storage.py).
MUT_INT = [
    ("M6 P-S37 sem limite antes (integradas)", "(?:[a-z0-9]+[_-]){0,8}(?:senha|password|passwd|pwd|secret|api[_-]?key|token)",
     "(?:[a-z0-9]+[_-])*(?:senha|password|passwd|pwd|secret|api[_-]?key|token)"),
    ("M7 P-S37 sem limite depois (integradas)", "api[_-]?key|token)(?:[_-][a-z0-9]+){0,8})", "api[_-]?key|token)(?:[_-][a-z0-9]+)*)"),
]
if "P-R104" in (base / "src/ai_coordinator/storage.py").read_text(encoding="utf-8"):
    MUT = MUT + [(n, o, w, "src/ai_coordinator/storage.py") for n, o, w in MUT_INT]
mortas = 0
for item in MUT:
    nome, old, new = item[:3]
    alvo = item[3] if len(item) > 3 else "src/ai_coordinator/secret_scrub.py"
    tmp = Path(tempfile.mkdtemp(prefix="m104-")) / "t"
    shutil.copytree(base, tmp, ignore=shutil.ignore_patterns("__pycache__"))
    f = tmp / alvo; t = f.read_text(encoding="utf-8")
    assert t.count(old) == 1, nome
    f.write_text(t.replace(old, new), encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(tmp / "src"), PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_r104_scrub_redos.py"],
                       cwd=tmp, env=env, capture_output=True, text=True, timeout=300)
    ultima = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:]
    morta = r.returncode != 0
    mortas += morta
    print(f"{nome}: {'MORTA' if morta else 'SOBREVIVEU'} ({ultima})", flush=True)
    shutil.rmtree(tmp.parent)
print(f"total: {mortas}/{len(MUT)} mortas")
