"""Universo de fatos verificaveis extraido por AST de um snapshot real do codigo (alpha.2 89f3b4f).

Cada fato tem chave, valor, arquivo e linhas de evidencia. O "oraculo" de verificacao e o
proprio AST do arquivo na versao corrente: barato, deterministico e independente dos agentes.
Mutacoes de fonte sao simuladas por versao de arquivo (o valor ganha sufixo @vN e o sha muda).
"""
import ast
import hashlib
import os
import re


class Fact:
    __slots__ = ("fid", "kind", "key", "base_value", "file", "lines")

    def __init__(self, fid, kind, key, value, file, lines):
        self.fid, self.kind, self.key, self.base_value, self.file, self.lines = fid, kind, key, value, file, tuple(lines)


class Corpus:
    def __init__(self, src_root):
        self.root = src_root
        self.files = {}      # rel -> text
        self.lines = {}      # rel -> list[str]
        self.base_sha = {}
        self.version = {}    # rel -> int (mutacoes simuladas)
        self.facts = []
        self.defs = {}       # nome -> [(rel, start, end)]
        self.refs = {}       # nome -> [(rel, line)]
        for dp, _, fns in os.walk(src_root):
            for fn in sorted(fns):
                if fn.endswith(".py"):
                    p = os.path.join(dp, fn)
                    rel = os.path.relpath(p, src_root)
                    t = open(p, encoding="utf-8").read()
                    self.files[rel] = t
                    self.lines[rel] = t.splitlines()
                    self.base_sha[rel] = hashlib.sha256(t.encode()).hexdigest()
                    self.version[rel] = 0
        self._extract()

    # ------------------------------------------------------------------ extracao
    def _extract(self):
        fid = 0
        calls = {}
        for rel, text in sorted(self.files.items()):
            tree = ast.parse(text)
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    end_sig = node.body[0].lineno - 1 if node.body else node.lineno
                    end_sig = max(node.lineno, end_sig)
                    params = [a.arg for a in node.args.posonlyargs + node.args.args + node.args.kwonlyargs]
                    self.defs.setdefault(node.name, []).append((rel, node.lineno, node.end_lineno))
                    if not node.name.startswith("__"):
                        self.facts.append(Fact(fid, "sig", f"{rel}::{node.name}@{node.lineno}", ",".join(params), rel,
                                               range(node.lineno, end_sig + 1)))
                        fid += 1
                elif isinstance(node, ast.ClassDef):
                    self.defs.setdefault(node.name, []).append((rel, node.lineno, node.end_lineno))
                    self.facts.append(Fact(fid, "class_file", node.name, rel, rel, [node.lineno]))
                    fid += 1
                elif isinstance(node, ast.Call):
                    f = node.func
                    name = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else None)
                    if name:
                        self.refs.setdefault(name, []).append((rel, node.lineno))
                        calls.setdefault(name, set()).add(rel)
            for node in tree.body:
                if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                    n = node.targets[0].id
                    if n.isupper() and isinstance(node.value, ast.Constant):
                        self.facts.append(Fact(fid, "const", f"{rel}::{n}", repr(node.value.value), rel,
                                               range(node.lineno, node.end_lineno + 1)))
                        self.defs.setdefault(n, []).append((rel, node.lineno, node.end_lineno))
                        fid += 1
        # fatos multiarquivo: quem chama X (somente nomes definidos no corpus, 2..6 arquivos chamadores)
        for name, rels in sorted(calls.items()):
            if name in self.defs and 2 <= len(rels) <= 6 and not name.startswith("_"):
                ev = [(r, ln) for r, ln in self.refs[name]]
                f = Fact(fid, "callers", name, ",".join(sorted(rels)), sorted(rels)[0], [])
                f.lines = tuple(ev)  # linhas em varios arquivos
                self.facts.append(f)
                fid += 1

    # ------------------------------------------------------------------ estado
    def sha(self, rel):
        v = self.version[rel]
        return self.base_sha[rel] if v == 0 else hashlib.sha256(f"{self.base_sha[rel]}@{v}".encode()).hexdigest()

    def mutate(self, rel):
        self.version[rel] += 1

    def value(self, fact):
        """Valor corrente (oraculo)."""
        v = self.version[fact.file]
        if fact.kind == "callers":
            v = max(self.version[r] for r in fact.base_value.split(","))
        return fact.base_value if v == 0 else f"{fact.base_value}@v{v}"

    def evidence(self, fact):
        if fact.kind == "callers":
            return set(fact.lines)
        return {(fact.file, ln) for ln in fact.lines}

    def fact_files(self, fact):
        return sorted({r for r, _ in self.evidence(fact)})

    # ------------------------------------------------------------------ ferramentas (bytes reais)
    def grep(self, name, cap=50):
        pat = re.compile(r"\b" + re.escape(name) + r"\b")
        out, ev = [], set()
        for rel in sorted(self.files):
            for i, line in enumerate(self.lines[rel], 1):
                if pat.search(line):
                    out.append(f"{rel}:{i}:{line}")
                    ev.add((rel, i))
                    if len(out) >= cap:
                        return "\n".join(out), ev, True
        return "\n".join(out), ev, False

    def read_full(self, rel):
        n = len(self.lines[rel])
        body = "\n".join(f"{i:>6}\t{l}" for i, l in enumerate(self.lines[rel], 1))
        return body, {(rel, i) for i in range(1, n + 1)}

    def read_range(self, rel, a, b, pad=0):
        a, b = max(1, a - pad), min(len(self.lines[rel]), b + pad)
        body = "\n".join(f"{i}:{self.lines[rel][i - 1]}" for i in range(a, b + 1))
        return f"{rel}\n{body}", {(rel, i) for i in range(a, b + 1)}

    def outline(self, rel):
        out = []
        for name, locs in self.defs.items():
            for r, a, _ in locs:
                if r == rel:
                    out.append((a, f"L{a} {self.lines[rel][a - 1].strip()[:120]}"))
        out.sort()
        return f"{rel}\n" + "\n".join(t for _, t in out), {(rel, a) for a, _ in out}
