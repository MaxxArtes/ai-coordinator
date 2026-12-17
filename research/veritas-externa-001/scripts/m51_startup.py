"""DUET-051: custo de partida do CLI. Uso: python3 m51_startup.py TREE OUT.json [N]"""
import json, os, subprocess, sys, statistics, time, tempfile
tree, out = sys.argv[1], sys.argv[2]; N = int(sys.argv[3]) if len(sys.argv) > 3 else 20
env = dict(os.environ, PYTHONPATH=os.path.join(tree, "src"), PYTHONDONTWRITEBYTECODE="0")
py = sys.executable
def run(args, **kw):
    t = time.perf_counter(); r = subprocess.run(args, env=env, capture_output=True, text=True, **kw); return time.perf_counter() - t, r
# warm bytecode cache
run([py, "-c", "import ai_coordinator.cli"])
res = {"tree": tree, "python": sys.version.split()[0], "N": N}
code = ("import sys,time;t=time.perf_counter();import ai_coordinator.cli as c;"
        "d=time.perf_counter()-t;m=[k for k in sys.modules if k.startswith('ai_coordinator')];"
        "x=[k for k in ('cryptography','mcp','sqlite3','tomllib','subprocess','urllib.request','ssl','http.client','multiprocessing','concurrent.futures','pydantic') if k in sys.modules];"
        "import json;print(json.dumps({'import_s':d,'pkg_modules':len(m),'mods':sorted(m),'heavy':x}))")
samples = []
for _ in range(N):
    _, r = run([py, "-c", code]); samples.append(json.loads(r.stdout))
res["import_cli_ms_median"] = round(statistics.median(s["import_s"] for s in samples) * 1000, 2)
res["pkg_modules_loaded"] = samples[0]["pkg_modules"]; res["mods"] = samples[0]["mods"]; res["heavy_loaded"] = samples[0]["heavy"]
base = [run([py, "-c", "pass"])[0] for _ in range(N)]
res["python_bare_ms_median"] = round(statistics.median(base) * 1000, 1)
with tempfile.TemporaryDirectory() as d:
    e = dict(env, AI_COORDINATOR_HOME=d)
    w = []
    for _ in range(N):
        t = time.perf_counter(); r = subprocess.run([py, "-m", "ai_coordinator", "--help"], env=e, capture_output=True, text=True); w.append(time.perf_counter() - t)
    res["cli_help_wall_ms_median"] = round(statistics.median(w) * 1000, 1); res["cli_help_rc"] = r.returncode
# importtime top contributors
r = subprocess.run([py, "-X", "importtime", "-c", "import ai_coordinator.cli"], env=env, capture_output=True, text=True)
rows = []
for line in r.stderr.splitlines():
    if line.startswith("import time:") and "|" in line and "self" not in line:
        parts = [p.strip() for p in line[len("import time:"):].split("|")]
        rows.append((int(parts[1]), int(parts[0]), parts[2]))
rows.sort(reverse=True)
res["importtime_top_cumulative_us"] = [{"cum_us": c, "self_us": s, "mod": m} for c, s, m in rows[:25]]
json.dump(res, open(out, "w"), indent=1)
print({k: v for k, v in res.items() if k not in ("mods", "importtime_top_cumulative_us")})
for x in res["importtime_top_cumulative_us"][:18]: print(x)
