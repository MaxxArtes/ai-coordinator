"""Custo de abrir o Store pela 1ª vez e de reabrir, com e sem P-E48. Uso: t48_open_cost.py TREE N"""
import json, statistics, subprocess, sys, os
TREE, N = sys.argv[1], int(sys.argv[2])
CODE = r'''
import sys, time, tempfile, json
from pathlib import Path
from ai_coordinator.storage import Store
first, again = [], []
for i in range(int(sys.argv[1])):
    with tempfile.TemporaryDirectory(dir="/home/claude") as td:
        t = time.perf_counter(); st = Store(Path(td) / "r"); first.append(time.perf_counter() - t); st.db.close()
        t = time.perf_counter(); st = Store(Path(td) / "r"); again.append(time.perf_counter() - t); st.db.close()
print(json.dumps({"first": first, "again": again}))
'''
p = subprocess.run([sys.executable, "-c", CODE, str(N)], capture_output=True, text=True, env={**os.environ, "PYTHONPATH": TREE + "/src"})
d = json.loads(p.stdout)
print(json.dumps({k: round(statistics.median(v) * 1000, 2) for k, v in d.items()}))
