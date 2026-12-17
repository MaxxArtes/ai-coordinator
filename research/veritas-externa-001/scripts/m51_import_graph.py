"""DUET-051: grafo de importações internas do pacote ai_coordinator (AST, sem executar).
Uso: python3 m51_import_graph.py TREE OUT.json"""
import ast, json, sys, os
from pathlib import Path
tree = Path(sys.argv[1]); out = sys.argv[2]
pkg = tree / "src" / "ai_coordinator"
mods = {}
for p in sorted(pkg.rglob("*.py")):
    if "__pycache__" in p.parts: continue
    rel = p.relative_to(pkg.parent).with_suffix("")
    name = ".".join(rel.parts)
    if name.endswith(".__init__"): name = name[: -len(".__init__")]
    mods[name] = p
def resolve(cur, node):
    base = cur if mods[cur].name == "__init__.py" else cur.rsplit(".", 1)[0]
    if isinstance(node, ast.ImportFrom):
        if node.level:
            parts = base.split(".")
            parts = parts[: len(parts) - (node.level - 1)]
            root = ".".join(parts + ([node.module] if node.module else []))
        else:
            root = node.module or ""
        subs = [f"{root}.{a.name}" for a in node.names]
        # "from pkg import mod" depende de mod (e do __init__ de pkg só se algum nome não for submódulo)
        cands = subs + ([root] if any(x not in mods for x in subs) else [])
    else:
        cands = [a.name for a in node.names]
    res = set()
    for c in cands:
        while c and c not in mods: c = c.rsplit(".", 1)[0] if "." in c else ""
        if c and c.startswith("ai_coordinator"): res.add(c)
    return res
edges = {}; ext = {}
for m, p in mods.items():
    t = ast.parse(p.read_text(encoding="utf-8"))
    top, lazy, e = set(), set(), set()
    for node in ast.walk(t):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            r = resolve(m, node) - {m}
            # top-level = direct child of module or of a module-level try/if
            is_top = any(node in getattr(s, "body", []) + getattr(s, "handlers", []) + getattr(s, "orelse", []) + getattr(s, "finalbody", []) or node is s for s in t.body) or node in t.body
            (top if is_top else lazy).update(r)
            if isinstance(node, ast.Import):
                e.update(a.name.split(".")[0] for a in node.names)
            elif not node.level and node.module:
                e.add(node.module.split(".")[0])
    edges[m] = {"top": sorted(top), "lazy": sorted(lazy - top)}
    ext[m] = sorted(x for x in e if x not in ("ai_coordinator", "__future__") and x not in sys.stdlib_module_names)
# Tarjan SCC on top-level edges and on all edges
def sccs(adj):
    idx, low, st, on, out, i = {}, {}, [], set(), [], [0]
    sys.setrecursionlimit(10000)
    def sc(v):
        idx[v] = low[v] = i[0]; i[0] += 1; st.append(v); on.add(v)
        for w in adj[v]:
            if w not in idx: sc(w); low[v] = min(low[v], low[w])
            elif w in on: low[v] = min(low[v], idx[w])
        if low[v] == idx[v]:
            comp = []
            while True:
                w = st.pop(); on.discard(w); comp.append(w)
                if w == v: break
            if len(comp) > 1: out.append(sorted(comp))
    for v in adj:
        if v not in idx: sc(v)
    return out
top_adj = {m: edges[m]["top"] for m in mods}
all_adj = {m: edges[m]["top"] + edges[m]["lazy"] for m in mods}
def reach(starts, adj):
    seen, st = set(), list(starts)
    while st:
        v = st.pop()
        if v in seen: continue
        seen.add(v); st.extend(adj[v])
    return seen
entries = [x for x in ("ai_coordinator.cli", "ai_coordinator.mcp_server", "ai_coordinator.api", "ai_coordinator.__main__") if x in mods]
fan_in = {m: sum(m in all_adj[o] for o in mods) for m in mods}
res = {
  "tree": str(tree), "n_modules": len(mods),
  "loc": {m: sum(1 for _ in p.open(encoding="utf-8")) for m, p in mods.items()},
  "edges": edges, "external": ext,
  "cycles_top": sccs(top_adj), "cycles_all": sccs(all_adj),
  "eager_from_cli": sorted(reach(["ai_coordinator.cli"], top_adj)),
  "reachable_any_entry": sorted(reach(entries, all_adj)),
  "unreachable_from_entries": sorted(set(mods) - reach(entries, all_adj)),
  "fan_in": dict(sorted(fan_in.items(), key=lambda kv: -kv[1])),
  "fan_out": {m: len(all_adj[m]) for m in mods},
}
json.dump(res, open(out, "w"), indent=1, ensure_ascii=False)
print("modules", len(mods), "cycles_top", res["cycles_top"], "\ncycles_all", res["cycles_all"])
print("eager_from_cli", len(res["eager_from_cli"]), "unreachable", res["unreachable_from_entries"])
print("fan_in top", list(res["fan_in"].items())[:6])
print("external", {m: v for m, v in ext.items() if v})
