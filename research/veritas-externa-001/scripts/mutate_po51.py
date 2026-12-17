"""DUET-051: mutantes do __init__ preguiçoso. Uso: mutate_po51.py TREE_PO51 TESTFILE OUT"""
import json, shutil, subprocess, sys, tempfile, os
from pathlib import Path
tree, test, out = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
init = tree / "src/ai_coordinator/__init__.py"; orig = init.read_text()
M = {
 "M1_sem_fallback_submodulo": ('        if not name.startswith("_"):', '        if False:'),
 "M2_opcional_vira_ImportError": ('        if module_name in _OPTIONAL:', '        if False:'),
 "M3_sem_dir": ('    return sorted(set(globals()) | set(_LAZY))', '    return sorted(globals())'),
 "M4_privado_tenta_submodulo": ('        if not name.startswith("_"):', '        if True:'),
 "M5_ansioso_de_volta": ('__version__ = ', 'from .openrouter import FreeModelRegistry as _x\n__version__ = '),
 "M6_sem_cache_globals": ('    globals()[name] = value\n', ''),
}
res = {}
try:
    for k, (a, b) in M.items():
        assert orig.count(a) == 1, k
        init.write_text(orig.replace(a, b))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", test], cwd=tree, env={**os.environ, "PYTHONPATH": "src"}, capture_output=True, text=True)
        res[k] = "morto" if r.returncode else "sobreviveu"; print(k, res[k], r.stdout.strip().splitlines()[-1])
finally:
    init.write_text(orig)
json.dump(res, open(out, "w"), indent=1, ensure_ascii=False)
