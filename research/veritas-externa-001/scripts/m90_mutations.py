"""Mutações de P-Z90: cada uma desfaz uma parte da correção; os testes devem pegar todas.
Uso: python3 m90_mutations.py <arvore_com_P-Z90_e_P-H59> <arquivo_de_testes>
Trabalha numa cópia em /tmp/m90mut; a árvore original não é alterada."""
import os
import shutil
import subprocess
import sys

src_tree, tests = sys.argv[1], sys.argv[2]
work = "/tmp/m90mut"
IN = "src/ai_coordinator/reconstruction.py"
CL = "src/ai_coordinator/cli.py"

M = {
    "M1 sucessor natural solto de novo": [(IN, """    for exit_node in exit_nodes:
        for succ in preserved_successors:
            new_edges.append(PlanEdge(from_node=exit_node, to_node=succ))
""", "")],
    "M2 no novo concluido aceito": [(IN, 'if rep_node.status != "pending":', 'if False:')],
    "M3 aresta entre existentes aceita": [(IN, "if e.from_node not in rep_node_ids and e.to_node not in rep_node_ids:", "if False:")],
    "M4 lista vazia vira cadeia": [(IN, "if replacement_edges is None and len(replacement_nodes) > 1:",
                                   "if not rep_edges and len(replacement_nodes) > 1:")],
    "M5 resumo do proponente substitui o automatico": [(IN, 'final_diff = f"{diff_summary} || Resumo automatico: {auto_diff}" if diff_summary else auto_diff',
                                                        "final_diff = diff_summary or auto_diff")],
    "M6 resumo sem os sucessores mantidos": [(IN, "    if preserved_successors:\n        diff_summary +=", "    if False:\n        diff_summary +=")],
    "M7 resumo sem as arestas com nos existentes": [(IN, "    if extra_links:\n", "    if False:\n")],
    "M8 previa sem religados": [(IN, "rewired_node_ids=rewired,", "rewired_node_ids=[],")],
    "M9 sem aviso de no concluido": [(IN, 'if _failed is not None and _failed.status == "completed":', "if False:")],
    "M10 cli sem erro de plano": [(CL, "HumanWorkspaceError, _DagErrorZ90)", "HumanWorkspaceError)")],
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
