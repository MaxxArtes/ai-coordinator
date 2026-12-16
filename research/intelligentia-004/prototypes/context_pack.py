"""INTELLIGENTIA 004 - context packing under a byte budget with verified memory (research prototype).

No model is called. A task is a set of facts (signature, constant, class location) about a real
workspace that changes between tasks. Each policy builds the context it would send up front; facts not
covered must be read afterwards (a fallback tool call). Quality is judged by an AST oracle on the
current files: a fact counts as answered only if the context holds its current evidence lines or a
memory value equal to the current value. A memory value that differs from the current value is a wrong
answer delivered as trusted.
"""
from __future__ import annotations

import ast
import hashlib
import os

PAD = 2


class Workspace:
    """Real files on disk plus an AST oracle with a per-file cache keyed by content sha."""

    def __init__(self, root: str):
        self.root = root
        self._cache = {}

    def text(self, rel):
        with open(os.path.join(self.root, rel), encoding="utf-8") as f:
            return f.read()

    def sha(self, rel):
        return hashlib.sha256(self.text(rel).encode()).hexdigest()

    def _index(self, rel):
        t = self.text(rel)
        h = hashlib.sha256(t.encode()).hexdigest()
        hit = self._cache.get(rel)
        if hit and hit[0] == h:
            return hit[1]
        idx = {}
        tree = ast.parse(t)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                end = max(node.lineno, (node.body[0].lineno - 1) if node.body else node.lineno)
                params = [a.arg for a in node.args.posonlyargs + node.args.args + node.args.kwonlyargs]
                idx.setdefault(("sig", node.name), []).append((node.lineno, end, ",".join(params)))
            elif isinstance(node, ast.ClassDef):
                idx.setdefault(("class_file", node.name), []).append((node.lineno, node.lineno, rel))
        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) \
                    and node.targets[0].id.isupper() and isinstance(node.value, ast.Constant):
                idx.setdefault(("const", node.targets[0].id), []).append(
                    (node.lineno, node.end_lineno, repr(node.value.value)))
        self._cache[rel] = (h, idx)
        return idx

    def locate(self, fact):
        """Current (start, end, value) of a fact, matched by kind+name nearest the original line."""
        idx = self._index(fact["file"])
        cands = idx.get((fact["kind"], fact["name"]), [])
        if not cands:
            return None
        return min(cands, key=lambda c: abs(c[0] - fact["line"]))

    def lines(self, rel, a, b):
        ls = self.text(rel).splitlines()
        a, b = max(1, a), min(len(ls), b)
        return "\n".join(f"{i}:{ls[i - 1]}" for i in range(a, b + 1)), (a, b)

    def range_hash(self, rel, a, b):
        ls = self.text(rel).splitlines()
        return hashlib.sha256("\n".join(ls[a - 1:b]).encode()).hexdigest()


class Memory:
    """Entries: key -> list of dict(value, file_sha, range_hash, verified, writer)."""

    def __init__(self):
        self.entries = {}

    def write(self, fact, value, ws: Workspace, verified=True, writer="coord"):
        loc = ws.locate(fact)
        rh = ws.range_hash(fact["file"], loc[0], loc[1]) if loc else None
        self.entries.setdefault(fact["key"], []).append(
            {"value": value, "file_sha": ws.sha(fact["file"]), "range_hash": rh, "verified": verified, "writer": writer})

    def lookup(self, fact, ws: Workspace, mode: str):
        """Return a value to serve, or None. mode: file_sha | range_hash | none | lww."""
        es = self.entries.get(fact["key"], [])
        if not es:
            return None
        if mode == "lww":
            return es[-1]["value"]
        if mode == "none":
            vs = [e for e in es if e["verified"]]
            return vs[-1]["value"] if vs else None
        es = [e for e in es if e["verified"]]
        if mode == "file_sha":
            cur = ws.sha(fact["file"])
            ok = [e for e in es if e["file_sha"] == cur]
        else:
            loc = ws.locate(fact)
            if loc is None:
                return None
            cur = ws.range_hash(fact["file"], loc[0], loc[1])
            ok = [e for e in es if e["range_hash"] == cur]
        values = {e["value"] for e in ok}
        return values.pop() if len(values) == 1 else None  # conflict or nothing -> fall back to reading


def symbol_map(defs, names=None):
    keys = sorted(defs) if names is None else sorted(n for n in names if n in defs)
    return "".join(f"{n} {r}:{a}-{z}\n" for n in keys for r, a, z in defs[n])


def merge(ranges):
    out = []
    for r, a, b in sorted(ranges):
        if out and out[-1][0] == r and a <= out[-1][2] + 1:
            out[-1] = (r, out[-1][1], max(out[-1][2], b))
        else:
            out.append((r, a, b))
    return out


def build(policy, task_facts, ws, defs, memory, budget, mem_mode):
    """Return dict(context_bytes, covered{fid: 'read'|value}, fallbacks[list of facts])."""
    ctx, covered, need = [], {}, []
    if policy == "full_map":
        ctx.append(symbol_map(defs))
        need = list(task_facts)
    elif policy == "selective":
        ctx.append(symbol_map(defs, {f["name"] for f in task_facts}))
        need = list(task_facts)
    else:  # budgeted (+ memory)
        need = []
        for f in task_facts:
            v = memory.lookup(f, ws, mem_mode) if mem_mode else None
            line = f"{f['key']} = {v}\n" if v is not None else None
            if line is not None and sum(len(x.encode()) for x in ctx) + len(line.encode()) <= budget:
                ctx.append(line); covered[f["fid"]] = ("mem", v)
            else:
                need.append(f)
    if policy in ("selective", "budgeted"):
        used = sum(len(x.encode()) for x in ctx)
        rngs = []
        for f in need:
            loc = ws.locate(f)
            if loc:
                rngs.append((f["file"], loc[0] - PAD, loc[1] + PAD, f))
        packed, rest = [], []
        for r, a, b in merge([(r, a, b) for r, a, b, _ in rngs]):
            text, (a2, b2) = ws.lines(r, a, b)
            blob = f"### {r}:{a2}-{b2}\n{text}\n"
            if policy == "selective" or used + len(blob.encode()) <= budget:
                packed.append((r, a2, b2)); ctx.append(blob); used += len(blob.encode())
        for r, a, b, f in rngs:
            if any(pr == r and pa <= a + PAD and b - PAD <= pb for pr, pa, pb in packed):
                covered[f["fid"]] = ("read", None)
        need = [f for f in need if f["fid"] not in covered]
        if policy == "budgeted" and need:  # pointers so the agent reads exactly what is missing
            ptr = symbol_map(defs, {f["name"] for f in need})
            if used + len(ptr.encode()) <= budget:
                ctx.append(ptr)
    return {"context_bytes": sum(len(x.encode()) for x in ctx), "covered": covered,
            "fallbacks": [f for f in task_facts if f["fid"] not in covered]}
