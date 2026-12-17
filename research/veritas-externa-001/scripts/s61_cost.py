"""Custo de P-D57.1: tempo de leituras comuns com e sem o cursor protegido, mesmo banco, rodadas intercaladas."""
import json, statistics, subprocess, sys, tempfile, os
CODE = r'''
import sys, time, json, tempfile
from pathlib import Path
from ai_coordinator.storage import Store
root = Path(tempfile.mkdtemp()); proj = root / "p"; proj.mkdir()
st = Store(root / "r"); ids = [st.new(str(proj), "g%d" % i)["id"] for i in range(50)]
out = {}
t = time.perf_counter()
for _ in range(20):
    for i in ids: st.db.execute("SELECT * FROM tasks WHERE id=?", (i,)).fetchone()
out["select_1000_ms"] = (time.perf_counter() - t) * 1e3
t = time.perf_counter()
for _ in range(200): st.context(str(proj))
out["context_200_ms"] = (time.perf_counter() - t) * 1e3
t = time.perf_counter()
for i in ids * 4: st.task(i)
out["task_200_ms"] = (time.perf_counter() - t) * 1e3
print(json.dumps(out))
'''
trees = sys.argv[1:-1]; OUT = sys.argv[-1]; res = {t: [] for t in trees}
for _ in range(7):
    for t in trees:
        p = subprocess.run([sys.executable, "-c", CODE], capture_output=True, text=True, env={**os.environ, "PYTHONPATH": t + "/src"})
        res[t].append(json.loads(p.stdout.strip().splitlines()[-1]))
summ = {t: {k: round(statistics.median(r[k] for r in res[t]), 2) for k in res[t][0]} for t in trees}
json.dump({"raw": res, "median": summ}, open(OUT, "w"), indent=1); print(json.dumps(summ, indent=1))
