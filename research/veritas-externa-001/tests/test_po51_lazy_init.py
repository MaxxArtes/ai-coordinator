"""DUET-051 / P-O51: __init__ preguiçoso. Rodar dentro da árvore: PYTHONPATH=src pytest <este arquivo>."""
import json, os, subprocess, sys, textwrap
import pytest

ENV = dict(os.environ, PYTHONPATH=os.pathsep.join(os.path.abspath(p) for p in os.environ.get("PYTHONPATH", "src").split(os.pathsep)))

def run(code):
    r = subprocess.run([sys.executable, "-c", textwrap.dedent(code)], env=ENV, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])

def test_cli_import_does_not_load_whole_package():
    out = run("""
        import sys, json, ai_coordinator.cli
        m = [k for k in sys.modules if k.startswith('ai_coordinator')]
        print(json.dumps({'n': len(m), 'openrouter': any(k.startswith('ai_coordinator.openrouter') for k in m),
                          'net': [k for k in ('urllib.request', 'http.client', 'ssl') if k in sys.modules]}))
    """)
    assert not out["openrouter"]
    assert out["net"] == []
    assert out["n"] <= 25

def test_bare_package_import_loads_nothing_else():
    out = run("""
        import sys, json, ai_coordinator
        print(json.dumps(sorted(k for k in sys.modules if k.startswith('ai_coordinator'))))
    """)
    assert out == ["ai_coordinator"]

def test_every_public_name_resolves_to_submodule_object():
    out = run("""
        import json, importlib, ai_coordinator as a
        bad = []
        for name in a.__all__:
            v = getattr(a, name)
            if getattr(v, '__module__', '').startswith('ai_coordinator') and hasattr(v, '__name__') and v.__name__ == name:
                if getattr(importlib.import_module(v.__module__), name) is not v: bad.append(name)
        print(json.dumps({'n': len(a.__all__), 'bad': bad}))
    """)
    assert out["n"] >= 260 and out["bad"] == []

def test_star_import_and_dir():
    out = run("""
        import json, ai_coordinator as a
        missing_dir = [x for x in a.__all__ if x not in dir(a)]  # antes de qualquer acesso
        ns = {}
        exec('from ai_coordinator import *', ns)
        print(json.dumps({'missing_star': [x for x in a.__all__ if x not in ns], 'missing_dir': missing_dir}))
    """)
    assert out == {"missing_star": [], "missing_dir": []}

def test_submodule_attribute_and_unknown_name():
    out = run("""
        import json, ai_coordinator as a
        print(json.dumps({'store': a.storage.Store.__name__, 'version': a.__version__, 'unknown': hasattr(a, 'nao_existe_xyz'),
                          'private': hasattr(a, '_nao_existe')}))
    """)
    assert out["store"] == "Store" and out["unknown"] is False and out["private"] is False
    assert out["version"].count(".") == 2

def test_missing_optional_dependency_keeps_core_working():
    out = run("""
        import sys, json
        class Block:
            def find_spec(self, name, path=None, target=None):
                if name == 'cryptography' or name.startswith('cryptography.'):
                    raise ImportError('bloqueado no teste')
                return None
        sys.meta_path.insert(0, Block())
        import ai_coordinator as a
        print(json.dumps({'signer': hasattr(a, 'Ed25519Signer'), 'store': hasattr(a, 'Store'),
                          'coordinator': hasattr(a, 'Coordinator')}))
    """)
    assert out == {"signer": False, "store": True, "coordinator": True}

def test_optional_failure_explains_cause():
    out = run("""
        import sys, json
        class Block:
            def find_spec(self, name, path=None, target=None):
                if name == 'cryptography' or name.startswith('cryptography.'):
                    raise ImportError('bloqueado no teste')
                return None
        sys.meta_path.insert(0, Block())
        import ai_coordinator as a
        try:
            a.Ed25519Signer; msg = ''
        except AttributeError as e:
            msg = str(e) + ' | ' + repr(e.__cause__)
        print(json.dumps({'msg': msg}))
    """)
    assert "bloqueado no teste" in out["msg"]

def test_cli_help_still_works(tmp_path):
    r = subprocess.run([sys.executable, "-m", "ai_coordinator", "--help"], env=dict(ENV, AI_COORDINATOR_HOME=str(tmp_path)),
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "usage" in r.stdout.lower()

def test_resolved_name_is_cached_on_module():
    out = run("""
        import json, ai_coordinator as a
        before = 'Store' in vars(a)
        a.Store
        print(json.dumps({'before': before, 'after': 'Store' in vars(a)}))
    """)
    assert out == {"before": False, "after": True}
