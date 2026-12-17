"""Aplica P-G99 (revisões de plano: id repetido, chave diferente do id, nó inválido, ciclo longo) em uma árvore.
Uso: python3 -I -B apply_g99.py <arvore>"""
import sys, pathlib
root = pathlib.Path(sys.argv[1]) / "src/ai_coordinator"

def sub(path, old, new, count=1):
    s = path.read_text()
    n = s.count(old)
    if n != count:
        raise SystemExit(f"{path.name}: trecho encontrado {n} vezes (esperado {count})")
    path.write_text(s.replace(old, new))

dag = root / "dag.py"
sub(dag, "from dataclasses import dataclass, field\n", "from collections import deque\nfrom dataclasses import dataclass, field\n")
sub(dag, '''    node_keys = set(nodes.keys())

    # 1. Check dangling edges
''', '''    node_keys = set(nodes.keys())

    # P-G99: cada nó precisa ser válido e estar guardado sob o próprio node_id;
    # senão a revisão gravada (que usa node_id) fica com arestas órfãs.
    for key, node in nodes.items():
        if key != node.node_id:
            raise DagValidationError(
                f"No guardado sob a chave '{key}' mas com node_id '{node.node_id}'"
            )
        node.validate()

    # 1. Check dangling edges
''')
sub(dag, '''    zero_in = [nid for nid, deg in in_degree.items() if deg == 0]
    sorted_nodes: List[str] = []

    while zero_in:
        curr = zero_in.pop(0)''', '''    zero_in = deque(nid for nid, deg in in_degree.items() if deg == 0)
    sorted_nodes: List[str] = []

    while zero_in:
        curr = zero_in.popleft()''')
sub(dag, '''    def dfs(u: str) -> bool:
        color[u] = GREY
        for v in adj.get(u, []):
            if color[v] == GREY:
                # Cycle detected! Reconstruct path
                cycle_nodes.append(v)
                curr = u
                while curr != v and curr is not None:
                    cycle_nodes.append(curr)
                    curr = parent[curr]
                cycle_nodes.append(v)
                cycle_nodes.reverse()
                return True
            elif color[v] == WHITE:
                parent[v] = u
                if dfs(v):
                    return True
        color[u] = BLACK
        return False
''', '''    def dfs(start: str) -> bool:
        # P-G99: busca em profundidade com pilha explícita; ciclos com mais de ~1.000 nós
        # estouravam a recursão do Python com RecursionError em vez de CycleDetectedError.
        color[start] = GREY
        stack = [(start, iter(adj.get(start, [])))]
        while stack:
            u, it = stack[-1]
            advanced = False
            for v in it:
                if color[v] == GREY:
                    # Cycle detected! Reconstruct path
                    cycle_nodes.append(v)
                    curr = u
                    while curr != v and curr is not None:
                        cycle_nodes.append(curr)
                        curr = parent[curr]
                    cycle_nodes.append(v)
                    cycle_nodes.reverse()
                    return True
                elif color[v] == WHITE:
                    parent[v] = u
                    color[v] = GREY
                    stack.append((v, iter(adj.get(v, []))))
                    advanced = True
                    break
            if not advanced:
                color[u] = BLACK
                stack.pop()
        return False
''')
st = root / "storage.py"
sub(st, '''                node = item if isinstance(item, PlanNode) else PlanNode.from_dict(item)
                nodes_dict[node.node_id] = node
''', '''                node = item if isinstance(item, PlanNode) else PlanNode.from_dict(item)
                if node.node_id in nodes_dict:
                    # P-G99: id repetido substituía o passo anterior sem aviso
                    raise DagValidationError(f"node_id repetido no plano: '{node.node_id}'")
                nodes_dict[node.node_id] = node
''', count=2)
print("P-G99 aplicado em", sys.argv[1])
