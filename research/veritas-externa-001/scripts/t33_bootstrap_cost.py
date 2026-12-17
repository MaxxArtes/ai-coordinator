"""DUET-033: tempo do bootstrap com N tarefas ativas de objetivo longo e prefixo comum (pior caso do P-C29.1).
Uso: PYTHONPATH=<arvore>/src python3 -P t33_bootstrap_cost.py N"""
import os, sys, tempfile, time, json
os.environ["AI_COORDINATOR_HOME"] = tempfile.mkdtemp()
from ai_coordinator.api import Coordinator
N = int(sys.argv[1]); SHARED = "Corrigir o relatório mensal consolidado de vendas por filial no painel comercial e conferir a carga noturna, filial "
with Coordinator() as c:
    p = tempfile.mkdtemp()
    with c.store.transaction():
        for i in range(N):
            c.store.new(p, f"{SHARED}{i:05d}") if hasattr(c.store, "new") else c.new_task(p, f"{SHARED}{i:05d}")
    ts = []
    for _ in range(7):
        t = time.perf_counter(); b = c.bootstrap(p); ts.append(time.perf_counter() - t)
    ts.sort(); print(json.dumps({"N": N, "p50_ms": round(ts[3] * 1000, 2), "max_ms": round(ts[-1] * 1000, 2), "bytes": len(json.dumps(b, ensure_ascii=False).encode())}))
