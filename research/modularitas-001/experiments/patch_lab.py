"""M23 - minimal Core patch (no rewrite) applied to a temporary copy of alpha.2, then re-measured.

Usage: python3 -m experiments.patch_lab <alpha2-root> <relocatable-python> [patch-out]
Patches: lazy manifest_auth/openrouter names (PEP 562), api.py without importing cli at module
load, packaged defaults via importlib.resources, Store.open_readonly for queries.
The product checkout is never modified; the unified diff is written to patch-out.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipapp
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]

INIT_BLOCK = re.compile(r"try:\n    from \.manifest_auth import \((?P<a>.*?)\)\n    from \.openrouter import \((?P<b>.*?)\)\n"
                        r"except ImportError:\n(?:    #.*\n)?    pass\n", re.S)
INIT_GETATTR = '''

def __getattr__(name):
    """Load signature support only when used, so a broken native cryptography cannot stop the Core."""
    if name not in _LAZY:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    import importlib
    module, attribute = _LAZY[name]
    value = getattr(importlib.import_module(f"{__name__}.{module}"), attribute)
    globals()[name] = value
    return value
'''


def lazy_init(text):
    m = INIT_BLOCK.search(text)
    assert m, "guarded manifest_auth/openrouter block not found"
    entries = []
    for module, names in (("manifest_auth", m.group("a")), ("openrouter", m.group("b"))):
        for item in filter(None, (x.strip() for x in names.replace("\n", " ").split(","))):
            original, _, alias = item.partition(" as ")
            entries.append(f"    {json.dumps((alias or original).strip())}: ({json.dumps(module)}, {json.dumps(original.strip())}),")
    block = "_LAZY = {\n" + "\n".join(entries) + "\n}\n" + INIT_GETATTR
    return text[:m.start()] + block + text[m.end():], len(entries)


API_OLD = "from .cli import Store, bootstrap as _bootstrap, export_context as _export_context, run_worker as _run_worker\n"
API_NEW = '''from .storage import Store


def _bootstrap(*args, **kwargs):
    from .cli import bootstrap
    return bootstrap(*args, **kwargs)


def _export_context(*args, **kwargs):
    from .cli import export_context
    return export_context(*args, **kwargs)


def _run_worker(*args, **kwargs):
    from .cli import run_worker
    return run_worker(*args, **kwargs)
'''
DATA_OLD = "            shutil.copyfile(PACKAGE_DIR / packaged, destination)\n"
DATA_NEW = ("            from importlib.resources import files\n"
            "            destination.write_bytes(files(__package__).joinpath(packaged).read_bytes())\n")
STORE_ANCHOR = "    def __init__(self, root: Union[str, Path], supervisor_key: Optional[str] = None):\n"
STORE_NEW = '''    @classmethod
    def open_readonly(cls, root: Union[str, Path]) -> "Store":
        """Query-only view: no schema setup, no secrets, no journal change, never waits for writers."""
        store = cls.__new__(cls)
        store.root = Path(root)
        store._lock = threading.RLock()
        uri = (store.root / "coordination.sqlite").resolve().as_uri() + "?mode=ro"
        store.db = sqlite3.connect(uri, uri=True, timeout=1.0, check_same_thread=False)
        store.db.row_factory = sqlite3.Row
        store.db.execute("PRAGMA query_only=1")
        store.mission_control = MissionControl(store)
        return store

'''


def replace_once(path, old, new):
    text = path.read_text()
    assert text.count(old) == 1, (path, old[:60])
    path.write_text(text.replace(old, new))


def patch_tree(src_root, dst_root):
    shutil.copytree(src_root, dst_root, ignore=shutil.ignore_patterns("__pycache__", "node_modules", ".git"))
    pkg = dst_root / "src" / "ai_coordinator"
    text, count = lazy_init((pkg / "__init__.py").read_text())
    (pkg / "__init__.py").write_text(text)
    replace_once(pkg / "api.py", API_OLD, API_NEW)
    replace_once(pkg / "data.py", DATA_OLD, DATA_NEW)
    replace_once(pkg / "storage.py", STORE_ANCHOR, STORE_NEW + STORE_ANCHOR)


def run(cmd, env, timeout=300, **kw):
    t = time.monotonic()
    r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=timeout, **kw)
    last = (r.stderr.strip().splitlines() or [""])[-1][:200]
    return {"exit": r.returncode, "ms": round((time.monotonic() - t) * 1000), "last_stderr": last, "stdout": r.stdout}


PROBE = ("import json,sys\nfrom ai_coordinator.api import Coordinator\n"
         "with Coordinator(sys.argv[1]) as c:\n t=c.new_task(sys.argv[2],'patch lab')\n"
         " print(json.dumps({'id':t['id'],'cli_loaded':'ai_coordinator.cli' in sys.modules,"
         "'crypto_loaded':'cryptography' in sys.modules}))")


def main(alpha, relocatable, patch_out=None):
    from experiments.interpreter_lab import run as run_tests, PURE, HOST_SITE
    alpha = Path(alpha)
    out = {}
    with tempfile.TemporaryDirectory(prefix="mod-patch-") as tmp:
        tmp = Path(tmp)
        patched = tmp / "patched"
        patch_tree(alpha, patched)
        diff = subprocess.run(["diff", "-ruN", "-x", "__pycache__", str(alpha / "src"), str(patched / "src")],
                              capture_output=True, text=True).stdout
        diff = diff.replace(str(alpha / "src"), "a/src").replace(str(patched / "src"), "b/src")
        diff = re.sub(r"^((?:---|\+\+\+) \S+)\t.*$", r"\1", diff, flags=re.M)
        if patch_out:
            Path(patch_out).write_text(diff)
        out["patch"] = {"files": diff.count("\n+++ ") + diff.startswith("+++ "),
                        "added": sum(1 for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++")),
                        "removed": sum(1 for l in diff.splitlines() if l.startswith("-") and not l.startswith("---"))}
        overlay = tmp / "overlay"
        overlay.mkdir()
        for name in PURE:
            if (HOST_SITE / name).exists():
                os.symlink(HOST_SITE / name, overlay / name)
        out["tests"] = {}
        for label, root in (("original", alpha), ("patched", patched)):
            out["tests"][label] = []
            for py in ("python3.11", "python3.12", "python3.13", relocatable):
                r = run_tests(py, root, overlay)
                out["tests"][label].append({k: r[k] for k in ("python", "exit", "summary", "counts")})
        # Core use on 3.11 (broken native cryptography on this host) and import layering.
        out["python311_core"] = {}
        for label, root in (("original", alpha), ("patched", patched)):
            (tmp / f"p-{label}").mkdir()
            env = dict(os.environ, PYTHONPATH=str(root / "src"), PYTHONDONTWRITEBYTECODE="1")
            r = run(["python3.11", "-c", PROBE, tmp / f"h-{label}", tmp / f"p-{label}"], env)
            out["python311_core"][label] = {k: r[k] for k in ("exit", "last_stderr")} | (
                json.loads(r["stdout"]) if r["exit"] == 0 else {})
        # Layering on a healthy interpreter: does importing the API load the CLI or cryptography?
        out["layering_python313"] = {}
        for label, root in (("original", alpha), ("patched", patched)):
            (tmp / f"q-{label}").mkdir()
            env = dict(os.environ, PYTHONPATH=str(root / "src"), PYTHONDONTWRITEBYTECODE="1")
            r = run(["python3.13", "-c", PROBE, tmp / f"g-{label}", tmp / f"q-{label}"], env)
            out["layering_python313"][label] = json.loads(r["stdout"]) if r["exit"] == 0 else r["last_stderr"]
        # Signature support still works when asked for (lazy load) on a healthy interpreter.
        env = dict(os.environ, PYTHONPATH=str(patched / "src"), PYTHONDONTWRITEBYTECODE="1")
        r = run(["python3.13", "-c", "import ai_coordinator as a;s=a.Ed25519Signer;print(s.__name__, 'cryptography' in __import__('sys').modules)"], env)
        out["lazy_signature_python313"] = {"exit": r["exit"], "stdout": r["stdout"].strip()}
        # Zipapp of the pure-Python package: create and resume with packaged defaults read from the zip.
        out["zipapp"] = {}
        for label, root in (("original", alpha), ("patched", patched)):
            stage = tmp / f"z-{label}"
            shutil.copytree(root / "src" / "ai_coordinator", stage / "ai_coordinator",
                            ignore=shutil.ignore_patterns("__pycache__"))
            pyz = tmp / f"{label}.pyz"
            zipapp.create_archive(stage, pyz, main="ai_coordinator.cli:main")
            home, proj = tmp / f"zh-{label}", tmp / f"zp-{label}"
            proj.mkdir()
            env = dict(os.environ, AI_COORDINATOR_HOME=str(home), PYTHONDONTWRITEBYTECODE="1")
            r = run(["python3.13", "-I", "-S", str(pyz), "new", "--project", str(proj), "--goal", "zip"], env)
            item = {"new_exit": r["exit"], "last_stderr": r["last_stderr"]}
            if r["exit"] == 0:
                tid = json.loads(r["stdout"])["id"]
                r2 = run(["python3.13", "-I", "-S", str(pyz), "resume", "--task", tid], env)
                item["resume_exit"] = r2["exit"]
                item["routes_seeded"] = (home / "routes.json").exists()
            out["zipapp"][label] = item
        # Store.open_readonly against API resume, with and without a writer holding the database.
        home, proj = tmp / "ro-home", tmp / "ro-proj"
        proj.mkdir()
        env = dict(os.environ, PYTHONPATH=str(patched / "src"), PYTHONDONTWRITEBYTECODE="1")
        r = run(["python3.13", "-c", "import sys,json\nfrom ai_coordinator.api import Coordinator\n"
                 "with Coordinator(sys.argv[1]) as c: print(c.new_task(sys.argv[2],'ro')['id'])", home, proj], env)
        tid = r["stdout"].strip()
        api = ("import sys,json\nfrom ai_coordinator.api import Coordinator\n"
               "with Coordinator(sys.argv[1]) as c: print(json.dumps(c.resume(sys.argv[2]),sort_keys=True))")
        ro = ("import sys,json\nfrom ai_coordinator.storage import Store\ns=Store.open_readonly(sys.argv[1])\n"
              "print(json.dumps({'task':s.task(sys.argv[2]),'recent_runs':s.runs(sys.argv[2])},sort_keys=True))")
        a = run(["python3.13", "-c", api, home, tid], env)
        b = run(["python3.13", "-c", ro, home, tid], env)
        holder = subprocess.Popen(["python3.13", "-c",
            "import sqlite3,sys,time\nc=sqlite3.connect(sys.argv[1],isolation_level=None)\n"
            "c.execute('BEGIN IMMEDIATE');c.execute('UPDATE tasks SET updated=updated')\n"
            "print('locked',flush=True);time.sleep(3);c.execute('COMMIT')", str(home / "coordination.sqlite")],
            stdout=subprocess.PIPE, text=True)
        holder.stdout.readline()
        c = run(["python3.13", "-c", ro, home, tid], env)
        holder.wait()
        out["open_readonly"] = {"equals_api": a["stdout"] == b["stdout"] and a["exit"] == 0,
                                "under_writer_exit": c["exit"], "under_writer_ms": c["ms"],
                                "under_writer_equals_api": c["stdout"] == a["stdout"]}
    return out


if __name__ == "__main__":
    json.dump(main(*sys.argv[1:4]), sys.stdout, indent=1)
