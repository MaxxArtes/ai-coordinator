"""Mutações de P-G99. Uso: python3 -I -B m99_mutations.py <arvore_com_patch> <saida.txt>"""
import sys, shutil, subprocess, tempfile, pathlib, os, resource
tree, out = pathlib.Path(sys.argv[1]), sys.argv[2]
DAG = "src/ai_coordinator/dag.py"
ST = "src/ai_coordinator/storage.py"
M = [
 ("M1 aceita chave diferente do node_id", DAG, "        if key != node.node_id:\n", "        if False:\n"),
 ("M2 não valida o nó", DAG, "            )\n        node.validate()\n", "            )\n"),
 ("M3 id repetido volta a substituir (as duas entradas)", ST, "                if node.node_id in nodes_dict:\n", "                if False:\n"),
 ("M4 pilha não marca o vizinho como em visita", DAG, "                    color[v] = GREY\n                    stack.append", "                    stack.append"),
 ("M5 pilha nunca fecha o nó (BLACK)", DAG, "                color[u] = BLACK\n                stack.pop()", "                stack.pop()"),
 ("M6 Kahn volta a pop(0) em lista", DAG, "    zero_in = deque(nid for nid, deg in in_degree.items() if deg == 0)\n    sorted_nodes: List[str] = []\n\n    while zero_in:\n        curr = zero_in.popleft()", "    zero_in = [nid for nid, deg in in_degree.items() if deg == 0]\n    sorted_nodes: List[str] = []\n\n    while zero_in:\n        curr = zero_in.pop(0)"),
 ("M7 caminho do ciclo sem o nó de retorno", DAG, "                    cycle_nodes.append(v)\n                    cycle_nodes.reverse()", "                    cycle_nodes.reverse()"),
 ("M8 sem avançar após empilhar", DAG, "                    advanced = True\n                    break\n", "                    advanced = True\n"),
]
lines, killed = [], 0
for name, rel, a, b in M:
    src = (tree / rel).read_text()
    n = src.count(a)
    if n < 1:
        lines.append(f"{name}: ERRO alvo encontrado {n} vezes"); continue
    d = pathlib.Path(tempfile.mkdtemp(prefix="m99_"))
    shutil.copytree(tree, d / "t")
    (d / "t" / rel).write_text(src.replace(a, b))
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(d / "t" / "src"), PATH="/usr/bin:/bin")
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", "tests/test_g99_plan_revisions.py"],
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
