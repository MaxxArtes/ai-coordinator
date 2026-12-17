"""DUET-022 (eficiência): gera um ai_coordinator/__init__.py preguiçoso (PEP 562).

Lê o __init__.py original, coleta todos os `from .mod import a as b` (inclusive dentro
do try/except ImportError) e escreve um __init__ que só importa o submódulo quando o
nome é acessado. Mantém __all__ e __version__ idênticos. Não altera nenhum outro arquivo.
Uso: python3 e22_lazy_init.py <arvore>   (reescreve <arvore>/src/ai_coordinator/__init__.py)
"""
import ast, sys, pathlib

def build(src: str) -> str:
    t = ast.parse(src)
    mapping, optional = {}, set()
    doc, keep = None, []
    def take(node, opt):
        for a in node.names:
            mapping[a.asname or a.name] = (node.module, a.name)
            if opt: optional.add(a.asname or a.name)
    for n in t.body:
        if isinstance(n, ast.Expr) and isinstance(getattr(n, 'value', None), ast.Constant) and doc is None:
            doc = n.value.value
        elif isinstance(n, ast.ImportFrom) and n.level == 1:
            take(n, False)
        elif isinstance(n, ast.Try):
            for m in n.body:
                assert isinstance(m, ast.ImportFrom) and m.level == 1
                take(m, True)
        elif isinstance(n, ast.Assign):
            keep.append(ast.unparse(n))
        else:
            raise SystemExit(f"nó não suportado: {ast.dump(n)[:120]}")
    lines = [repr(doc or ""), "import importlib as _il", ""]
    lines += keep
    lines.append("_LAZY = {")
    for k, (mod, attr) in sorted(mapping.items()):
        lines.append(f"    {k!r}: ({mod!r}, {attr!r}),")
    lines.append("}")
    lines.append(f"_OPTIONAL = frozenset({sorted(optional)!r})")
    lines += [
        "",
        "def __getattr__(name):",
        "    try:",
        "        mod, attr = _LAZY[name]",
        "    except KeyError:",
        "        raise AttributeError(f'module {__name__!r} has no attribute {name!r}') from None",
        "    try:",
        "        value = getattr(_il.import_module('.' + mod, __name__), attr)",
        "    except ImportError:",
        "        if name in _OPTIONAL:",
        "            raise AttributeError(name) from None",
        "        raise",
        "    globals()[name] = value",
        "    return value",
        "",
        "def __dir__():",
        "    return sorted(set(globals()) | set(_LAZY))",
        "",
    ]
    return "\n".join(lines)

if __name__ == "__main__":
    p = pathlib.Path(sys.argv[1]) / "src/ai_coordinator/__init__.py"
    out = build(p.read_text())
    p.write_text(out)
    print(f"reescrito {p} ({len(out)} bytes)")
