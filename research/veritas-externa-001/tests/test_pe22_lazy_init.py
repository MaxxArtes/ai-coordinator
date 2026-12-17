"""P-E22: o __init__ preguiçoso expõe exatamente os mesmos objetos que o original.
Rodar com LAZY_TREE=<árvore com P-E22> ORIG_TREE=<árvore original>."""
import os, subprocess, sys, json, pytest

LAZY = os.environ.get("LAZY_TREE"); ORIG = os.environ.get("ORIG_TREE")
pytestmark = pytest.mark.skipif(not (LAZY and ORIG), reason="defina LAZY_TREE e ORIG_TREE")

PROBE = r"""
import json, sys, ai_coordinator as a
out = {}
for n in sorted(set(a.__all__)):
    try:
        v = getattr(a, n); out[n] = f"{getattr(v,'__module__','?')}.{getattr(v,'__qualname__',type(v).__name__)}"
    except AttributeError:
        out[n] = "<ausente>"
out['__version__'] = a.__version__
print(json.dumps(out))
"""

def _run(tree, code):
    env = dict(os.environ, PYTHONPATH=tree + "/src")
    return subprocess.run([sys.executable, "-P", "-c", code], env=env, capture_output=True, text=True, check=True).stdout

def test_same_public_surface():
    assert json.loads(_run(LAZY, PROBE)) == json.loads(_run(ORIG, PROBE))

def test_import_does_not_load_api_until_used():
    code = "import sys, ai_coordinator.cli; print('ai_coordinator.api' in sys.modules, 'ai_coordinator.openrouter' in sys.modules)"
    assert _run(LAZY, code).split() == ["False", "False"]

def test_unknown_name_raises_attribute_error():
    code = "import ai_coordinator as a\ntry:\n    a.nao_existe\nexcept AttributeError:\n    print('ok')"
    assert _run(LAZY, code).strip() == "ok"

def test_star_import_still_works():
    code = "from ai_coordinator import *\nprint(Coordinator.__name__)"
    assert _run(LAZY, code).strip() == "Coordinator"
