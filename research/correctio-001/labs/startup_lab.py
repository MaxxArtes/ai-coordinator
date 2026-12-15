"""Startup lab: cold (no bytecode cache) and warm wall time for the entry points, against a
copy of the package so __pycache__ can be cleared. Usage: startup_lab.py SRC_DIR REPS"""
import json, os, shutil, statistics, subprocess, sys, tempfile, time
from pathlib import Path
src = Path(sys.argv[1]); reps = int(sys.argv[2])
CASES = {
    "import_package": "import ai_coordinator",
    "import_cli": "import ai_coordinator.cli",
    "import_mcp_server": "import ai_coordinator.mcp_server",
    "open_store_existing_data": "from ai_coordinator.storage import Store; import sys; Store(sys.argv[1]).close() if hasattr(Store,'close') else Store(sys.argv[1]).db.close()",
    "cli_help": "import sys; sys.argv=['ai-coordinator','--help']\ntry:\n  import runpy; runpy.run_module('ai_coordinator', run_name='__main__')\nexcept SystemExit: pass",
}
def timed(code, env, arg):
    a = time.perf_counter(); r = subprocess.run([sys.executable, "-c", code, arg], env=env, capture_output=True, text=True); d = time.perf_counter() - a
    return d, r.returncode, r.stderr[-200:]
with tempfile.TemporaryDirectory() as tmp:
    copy = Path(tmp) / "src"; shutil.copytree(src, copy, ignore=shutil.ignore_patterns("__pycache__"))
    data = Path(tmp) / "data"
    env = dict(os.environ, PYTHONPATH=str(copy), AI_COORDINATOR_HOME=str(data))
    subprocess.run([sys.executable, "-B", "-c", "from ai_coordinator.storage import Store; import sys; s=Store(sys.argv[1]); s.db.close()", str(data)], env=env, check=True)
    out = {"src": str(src), "python": sys.version.split()[0], "reps": reps, "cases": {}}
    for name, code in CASES.items():
        cold, warm, rcs = [], [], set()
        for _ in range(reps):
            for pc in copy.rglob("__pycache__"): shutil.rmtree(pc)
            d, rc, err = timed(code, env, str(data)); cold.append(d); rcs.add(rc)
            d, rc, err2 = timed(code, env, str(data)); warm.append(d); rcs.add(rc)
        out["cases"][name] = {"cold_median_ms": round(statistics.median(cold) * 1000, 1), "cold_max_ms": round(max(cold) * 1000, 1),
                              "warm_median_ms": round(statistics.median(warm) * 1000, 1), "warm_max_ms": round(max(warm) * 1000, 1),
                              "exit_codes": sorted(rcs), "stderr_tail": err2 if rcs != {0} else ""}
    base = [timed("pass", env, "")[0] for _ in range(reps)]
    out["python_baseline_ms"] = round(statistics.median(base) * 1000, 1)
print(json.dumps(out, indent=1))
