"""DUET-063: tempo de parede de comandos comuns da CLI, árvores intercaladas, mediana de N. Uso: s63_cmd_time.py OUT N TREE..."""
import json, os, statistics, subprocess, sys, tempfile, time
from pathlib import Path
OUT, N, TREES = sys.argv[1], int(sys.argv[2]), sys.argv[3:]
res = {}
with tempfile.TemporaryDirectory() as td:
    td = Path(td); (td / "proj").mkdir()
    def env(t): return {**os.environ, "PYTHONPATH": f"{t}/src", "AI_COORDINATOR_HOME": str(td / ("home_" + Path(t).name))}
    ids = {}
    for t in TREES:
        p = subprocess.run([sys.executable, "-m", "ai_coordinator.cli", "new", "--project", "proj", "--goal", "medida"], env=env(t), cwd=td, capture_output=True, text=True)
        ids[t] = json.loads(p.stdout)["id"] if p.stdout.strip().startswith("{") else None
    cmds = {"python_vazio": lambda t: [sys.executable, "-c", "pass"],
            "context": lambda t: [sys.executable, "-m", "ai_coordinator.cli", "context", "--project", "proj"],
            "resume": lambda t: [sys.executable, "-m", "ai_coordinator.cli", "resume", "--task", ids[t]],
            "new": lambda t: [sys.executable, "-m", "ai_coordinator.cli", "new", "--project", "proj", "--goal", "outra"]}
    raw = {t: {c: [] for c in cmds} for t in TREES}
    for _ in range(N):
        for c, f in cmds.items():
            for t in TREES:
                s = time.perf_counter(); p = subprocess.run(f(t), env=env(t), cwd=td, capture_output=True, text=True)
                raw[t][c].append((time.perf_counter() - s) * 1e3)
                assert p.returncode == 0, (t, c, p.stderr[-300:])
    res = {"median_ms": {t: {c: round(statistics.median(v), 1) for c, v in d.items()} for t, d in raw.items()}, "raw": raw, "n": N}
json.dump(res, open(OUT, "w"), indent=1); print(json.dumps(res["median_ms"], indent=1))
