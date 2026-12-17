"""DUET-058: quanto custa abrir o Store com a verificacao (P-D57) conforme o banco cresce.
Enche o banco com linhas de 1 KB numa tabela com indice e mede a abertura com AI_COORDINATOR_DB_CHECK=off/quick/full.
Cache do sistema quente (nao consigo esvaziar o cache do disco aqui). Uso: s58_check_cost.py OUT MB1,MB2,..."""
import json, os, sqlite3, statistics, sys, tempfile, time
from pathlib import Path
from ai_coordinator.storage import Store
OUT, SIZES = sys.argv[1], [int(x) for x in sys.argv[2].split(",")]
res = []
with tempfile.TemporaryDirectory(dir="/home/claude") as td:
    root = Path(td) / "root"; Store(root).db.close()
    db = root / "coordination.sqlite"; filled = 0
    for mb in SIZES:
        con = sqlite3.connect(db); con.execute("CREATE TABLE IF NOT EXISTS filler(id INTEGER PRIMARY KEY, k TEXT, v TEXT)")
        con.execute("CREATE INDEX IF NOT EXISTS filler_k ON filler(k)")
        need = mb * 1024 - filled
        con.executemany("INSERT INTO filler(k, v) VALUES (?, ?)", ((f"k{filled+i:09d}", "x" * 1000) for i in range(max(need, 0))))
        con.commit(); con.execute("PRAGMA wal_checkpoint(TRUNCATE)"); con.close(); filled = max(filled, mb * 1024)
        row = {"target_mb": mb, "file_mb": round(db.stat().st_size / 2**20, 1)}
        for mode in ("off", "quick", "full"):
            os.environ["AI_COORDINATOR_DB_CHECK"] = mode; ts = []
            for _ in range(3):
                t0 = time.perf_counter(); st = Store(root); ts.append((time.perf_counter() - t0) * 1000); st.db.close()
            row[mode + "_ms"] = round(statistics.median(ts), 1)
        res.append(row); print(row, flush=True)
json.dump(res, open(OUT, "w"), indent=1)
