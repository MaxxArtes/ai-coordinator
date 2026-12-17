"""Custo de P-K79: mediana de Store.task() e de Store.checkpoint() com snapshot de ~1 KB e ~11 KB.
Uso: e79_cost.py TREE  (imprime JSON numa linha)"""
import json, os, statistics, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]) / "src")); os.environ.pop("AI_COORDINATOR_ROLE", None)
from ai_coordinator.storage import Store
out = {"tree": Path(sys.argv[1]).name}
with tempfile.TemporaryDirectory() as td:
    td = Path(td); (td / "p").mkdir(); s = Store(td / "r")
    for label, size in (("1KB", 1000), ("10KB", 10000)):
        t = s.new(str(td / "p"), "objetivo de custo", mirror=False)
        def pl(ch):
            return {"next_step": ch * 800} if size < 5000 else {"next_step": ch * 4800, "summary": ch * 4800}
        t = s.checkpoint(t["id"], t["revision"], pl("x"))
        reads = []
        for _ in range(2000):
            a = time.perf_counter(); s.task(t["id"]); reads.append(time.perf_counter() - a)
        cps = []
        for i in range(300):
            a = time.perf_counter(); t = s.checkpoint(t["id"], t["revision"], pl("y" if i % 2 else "x")); cps.append(time.perf_counter() - a)
        out[label] = {"task_us_mediana": round(statistics.median(reads) * 1e6, 1), "checkpoint_us_mediana": round(statistics.median(cps) * 1e6, 1)}
    s.db.close()
print(json.dumps(out))
