"""DUET-032 (modularidade, estática): grafo de importações internas de ai_coordinator.
Conta módulos, linhas, arestas, componentes fortemente conexos (ciclos), maior fan-in/fan-out e quantos módulos
cada ponto de entrada (cli, mcp_server, api) puxa transitivamente. Uso: python3 s32_import_graph.py <arvore> OUT.json"""
import ast, json, os, sys
root = os.path.join(sys.argv[1], "src", "ai_coordinator")
mods = {f[:-3]: os.path.join(root, f) for f in os.listdir(root) if f.endswith(".py")}
edges = {m: set() for m in mods}; lines = {}
for m, p in mods.items():
    src = open(p, encoding="utf-8").read(); lines[m] = src.count("\n")
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.ImportFrom):
            if node.level == 1 and node.module:
                t = node.module.split(".")[0]
                if t in mods: edges[m].add(t)
            elif node.level == 1 and not node.module:
                for a in node.names:
                    if a.name in mods: edges[m].add(a.name)
            elif node.module and node.module.startswith("ai_coordinator"):
                parts = node.module.split(".")
                if len(parts) > 1 and parts[1] in mods: edges[m].add(parts[1])
                elif len(parts) == 1:
                    for a in node.names:
                        if a.name in mods: edges[m].add(a.name)
        elif isinstance(node, ast.Import):
            for a in node.names:
                parts = a.name.split(".")
                if parts[0] == "ai_coordinator" and len(parts) > 1 and parts[1] in mods: edges[m].add(parts[1])
for m in edges: edges[m].discard(m)
# Tarjan
idx, low, on, st, sccs, c = {}, {}, set(), [], [], [0]
sys.setrecursionlimit(10000)
def sc(v):
    idx[v] = low[v] = c[0]; c[0] += 1; st.append(v); on.add(v)
    for w in edges[v]:
        if w not in idx: sc(w); low[v] = min(low[v], low[w])
        elif w in on: low[v] = min(low[v], idx[w])
    if low[v] == idx[v]:
        comp = []
        while True:
            w = st.pop(); on.discard(w); comp.append(w)
            if w == v: break
        sccs.append(sorted(comp))
for v in edges:
    if v not in idx: sc(v)
def reach(s):
    seen, todo = set(), [s]
    while todo:
        x = todo.pop()
        for y in edges.get(x, ()):
            if y not in seen: seen.add(y); todo.append(y)
    return seen
fan_in = {m: sum(m in e for e in edges.values()) for m in mods}
cyc = [s for s in sccs if len(s) > 1]
res = {"modules": len(mods), "lines": sum(lines.values()), "edges": sum(len(e) for e in edges.values()),
       "cycles": [{"size": len(s), "modules": s, "lines": sum(lines[x] for x in s)} for s in cyc],
       "largest_modules": sorted(((lines[m], m) for m in mods), reverse=True)[:8],
       "top_fan_out": sorted(((len(edges[m]), m) for m in mods), reverse=True)[:6],
       "top_fan_in": sorted(((fan_in[m], m) for m in mods), reverse=True)[:6],
       "transitive": {e: {"modules": len(reach(e)), "lines": sum(lines[x] for x in reach(e))} for e in ("cli", "mcp_server", "api", "storage", "knowledge") if e in mods}}
json.dump(res, open(sys.argv[2], "w"), indent=1); print(json.dumps(res, indent=1)[:3000])
