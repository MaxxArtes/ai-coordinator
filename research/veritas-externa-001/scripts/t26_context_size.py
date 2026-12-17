"""DUET-026 (tokens sem inferência): quanto contexto o coordenador entrega ao agente a cada sessão.
Mede bytes (e tokens estimados por bytes/4, rotulados como estimativa) de bootstrap(project) com T tarefas
ativas, e de resume(task) com o checkpoint no limite. Uso: PYTHONPATH=<arvore>/src python3 -P t26_context_size.py ROTULO OUT"""
import json, os, sys, tempfile
home = tempfile.mkdtemp(); os.environ["AI_COORDINATOR_HOME"] = home
from ai_coordinator.api import Coordinator
proj = tempfile.mkdtemp()
res = {"tree": sys.argv[1], "bootstrap": {}, "resume": {}}
with Coordinator() as c:
    made = 0
    for T in (1, 5, 20, 50, 100):
        while made < T:
            t = c.new_task(proj, f"objetivo {made} " + "x" * 200); made += 1
            c.checkpoint(t["id"], t["revision"], {"summary": "s" * 1500, "next_step": "passo " + "y" * 300})
        b = json.dumps(c.bootstrap(proj), ensure_ascii=False)
        res["bootstrap"][T] = {"bytes": len(b.encode()), "est_tokens_bytes4": len(b.encode()) // 4}
    t = c.new_task(proj, "grande"); rev = t["revision"]
    for k in range(1, 4):
        r = c.checkpoint(t["id"], rev, {"summary": "z" * 4900}); rev = r.get("revision", rev + 1)
    out = json.dumps(c.resume(t["id"]), ensure_ascii=False)
    res["resume"] = {"bytes": len(out.encode()), "est_tokens_bytes4": len(out.encode()) // 4}
print(json.dumps(res)); open(sys.argv[2], "w").write(json.dumps(res))
