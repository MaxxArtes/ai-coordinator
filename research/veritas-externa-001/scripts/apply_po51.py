"""DUET-051 P-O51: troca o __init__.py ansioso por um preguiçoso (PEP 562), mesma API pública.
Uso: python3 apply_po51.py TREE"""
import ast, sys, pprint
from pathlib import Path
p = Path(sys.argv[1]) / "src" / "ai_coordinator" / "__init__.py"
src = p.read_text(encoding="utf-8"); t = ast.parse(src)
doc = ast.get_docstring(t) or ""
lazy, optional, allnames, version = {}, set(), None, None
def take(node, opt):
    for a in node.names:
        name = a.asname or a.name
        mod = "." * node.level + (node.module or "")
        if name in lazy and lazy[name] != (mod, a.name): raise SystemExit(f"conflito {name}")
        lazy[name] = (mod, a.name)
        if opt: optional.add(mod)
for n in t.body:
    if isinstance(n, ast.ImportFrom): take(n, False)
    elif isinstance(n, ast.Try):
        assert [h.type.id for h in n.handlers] == ["ImportError"], "try inesperado"
        for b in n.body:
            assert isinstance(b, ast.ImportFrom); take(b, True)
    elif isinstance(n, ast.Assign) and n.targets[0].id == "__all__": allnames = ast.literal_eval(n.value)
    elif isinstance(n, ast.Assign) and n.targets[0].id == "__version__": version = ast.literal_eval(n.value)
    elif isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant): pass
    else: raise SystemExit(f"instrução inesperada na linha {n.lineno}")
pkgdir = p.parent
mods = {q.stem for q in pkgdir.glob("*.py")} | {q.name for q in pkgdir.iterdir() if (q / "__init__.py").exists()}
clash = sorted(set(lazy) & mods)
assert not clash, f"nome exportado igual a submódulo: {clash}"
assert version and allnames is not None
out = f'''"""{doc}

As importações são preguiçosas (PEP 562): ``from ai_coordinator import X`` continua
funcionando, mas cada submódulo só é carregado quando um nome dele é usado. Assim o CLI e
quem importa só ``ai_coordinator.storage`` não pagam pelo pacote inteiro.
"""
from __future__ import annotations

import importlib as _importlib

__version__ = {version!r}

# nome público -> (submódulo relativo, atributo)
_LAZY: dict[str, tuple[str, str]] = {pprint.pformat(lazy, width=100, sort_dicts=True)}

# Submódulos que antes ficavam dentro de ``try/except ImportError``: se faltar dependência,
# o nome continua ausente (AttributeError), agora com a causa encadeada.
_OPTIONAL = frozenset({sorted(optional)!r})

__all__ = {pprint.pformat(allnames, width=100)}


def __getattr__(name: str):
    target = _LAZY.get(name)
    if target is None:
        # ``ai_coordinator.storage`` como atributo também era carregado antes; mantém isso.
        if not name.startswith("_"):
            try:
                module = _importlib.import_module(f"{{__name__}}.{{name}}")
            except ModuleNotFoundError as exc:
                if exc.name != f"{{__name__}}.{{name}}":
                    raise
            else:
                return module
        raise AttributeError(f"module {{__name__!r}} has no attribute {{name!r}}")
    module_name, attr = target
    try:
        module = _importlib.import_module(module_name, __name__)
    except ImportError as exc:
        if module_name in _OPTIONAL:
            raise AttributeError(
                f"module {{__name__!r}} has no attribute {{name!r}} "
                f"(dependência opcional ausente: {{exc}})"
            ) from exc
        raise
    value = getattr(module, attr)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(_LAZY))
'''
compile(out, str(p), "exec")
p.write_text(out, encoding="utf-8")
print("ok", len(lazy), "nomes,", len(optional), "opcionais,", len(allnames), "em __all__")
