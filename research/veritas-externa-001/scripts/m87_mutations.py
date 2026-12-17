"""Mutações de P-V87: cada uma desfaz uma parte da correção; os testes devem pegar todas.
Uso: python3 m87_mutations.py <arvore_com_P-V87> <arquivo_de_testes>
Trabalha numa cópia em /tmp/m87mut; a árvore original não é alterada."""
import os
import shutil
import subprocess
import sys

src_tree, tests = sys.argv[1], sys.argv[2]
work = "/tmp/m87mut"
REL = "src/ai_coordinator/availability.py"

M = {
    "M1 401 em qualquer lugar": [('"401" in codes', '"401" in msg_lower')],
    "M2 429 em qualquer lugar": [('"429" in codes', '"429" in msg_lower')],
    "M3 404 em qualquer lugar": [('"404" in codes', '"404" in msg_lower')],
    "M4 chave invalida esquecida": [('        or "invalid api key" in msg_lower\n', ''),
                                    ('        or "please run /login" in msg_lower\n', '')],
    "M5 Retry-After ate 24 h": [('min(max(3600.0, float(info["cooldown"])), float(retry_after))',
                                 'min(86400.0, float(retry_after))')],
    "M6 linha livre sem teto": [('info = {**info, "cooldown": min(int(info["cooldown"]), 300)}', 'pass')],
    "M7 codigo dentro de numero": [('(4\\d\\d|5\\d\\d)(?![0-9])', '(4\\d\\d|5\\d\\d)')],
    "M8 linha livre vira so modelo": [('info = {**info, "cooldown": min(int(info["cooldown"]), 300)}',
                                       'info = {**info, "scope": "model", "cooldown": min(int(info["cooldown"]), 300)}')],
}

base = open(os.path.join(src_tree, REL), encoding="utf-8").read()
for nome, trocas in M.items():
    if os.path.exists(work):
        shutil.rmtree(work)
    shutil.copytree(src_tree, work, ignore=shutil.ignore_patterns("__pycache__"))
    s = base
    for a, b in trocas:
        assert s.count(a) == 1, (nome, a)
        s = s.replace(a, b)
    open(os.path.join(work, REL), "w", encoding="utf-8").write(s)
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", tests],
                       cwd="/tmp", env={**os.environ, "PYTHONPATH": work + "/src"},
                       capture_output=True, text=True, timeout=100)
    ult = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:]
    print(f"{nome}: {'PEGA' if r.returncode != 0 else 'ESCAPOU'} ({ult})")
shutil.rmtree(work)
