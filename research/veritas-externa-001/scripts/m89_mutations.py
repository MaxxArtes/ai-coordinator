"""Mutações de P-Y89: cada uma desfaz uma parte da correção; os testes devem pegar todas.
Uso: python3 m89_mutations.py <arvore_com_P-Y89_e_P-H59> <arquivo_de_testes>
Trabalha numa cópia em /tmp/m89mut; a árvore original não é alterada."""
import os
import shutil
import subprocess
import sys

src_tree, tests = sys.argv[1], sys.argv[2]
work = "/tmp/m89mut"
IN = "src/ai_coordinator/insights.py"
CL = "src/ai_coordinator/cli.py"

M = {
    "M1 explorar nao herda": [(IN, '''        visibility = _mais_restrita_y89(
            visibility, *self._visibilidade_experiencias_y89([l["experience_id"] for l in past_lessons])
        )
''', '')],
    "M2 reavaliar nao herda": [(IN, '''            visibility=_mais_restrita_y89(
                ExperienceVisibility.PROJECT_SHARED, *(r.visibility for r in remedies[:1])
            ),''', '            visibility=ExperienceVisibility.PROJECT_SHARED,')],
    "M3 conectar nao herda": [(IN, 'visibility=_mais_restrita_y89(ExperienceVisibility.PROJECT_SHARED, primary.visibility),',
                               'visibility=ExperienceVisibility.PROJECT_SHARED,')],
    "M4 agente sem lista leva tudo": [(IN, 'source_lessons = [l for l in source_lessons if l.visibility == ExperienceVisibility.GLOBAL_AUTHORIZED]',
                                       'pass')],
    "M5 sem limpeza de segredos": [(IN, '''        for campo in ("content", "alternatives", "suggested_first_step", "provenance", "metadata"):
            setattr(insight, campo, _limpa_y89(getattr(insight, campo)))
''', '')],
    "M6 id sumido conta como compartilhado": [(IN, 'return [achadas.get(i, "private_human") for i in ids]',
                                              'return [achadas.get(i, "project_shared") for i in ids]')],
    "M7 cli sem portao no modo estrito": [(CL, '                    store._require_human_grant("memory_human", project=alvo)\n',
                                           '                    pass\n')],
    "M8 ordem de visibilidade invertida": [(IN, 'return min(vis, key=lambda v: _VIS_ORDEM_Y89.get(v, 0)) if vis else "private_human"',
                                            'return max(vis, key=lambda v: _VIS_ORDEM_Y89.get(v, 0)) if vis else "private_human"')],
}

base = {rel: open(os.path.join(src_tree, rel), encoding="utf-8").read() for rel in (IN, CL)}
for nome, trocas in M.items():
    if os.path.exists(work):
        shutil.rmtree(work)
    shutil.copytree(src_tree, work, ignore=shutil.ignore_patterns("__pycache__"))
    s = dict(base)
    for rel, a, b in trocas:
        assert s[rel].count(a) == 1, (nome, a)
        s[rel] = s[rel].replace(a, b)
    for rel in s:
        open(os.path.join(work, rel), "w", encoding="utf-8").write(s[rel])
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", tests],
                       cwd="/tmp", env={**os.environ, "PYTHONPATH": work + "/src", "PYTHONDONTWRITEBYTECODE": "1"},
                       capture_output=True, text=True, timeout=100)
    ult = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:]
    print(f"{nome}: {'PEGA' if r.returncode != 0 else 'ESCAPOU'} ({ult})")
shutil.rmtree(work)
