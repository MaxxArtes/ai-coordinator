"""DUET-029 · tarefas ativas escondidas pelo bootstrap (LIMIT 8, sem total nem aviso).
Coordenador real (api.Coordinator, SQLite real em diretório temporário) + agente SIMULADO determinístico que segue o
protocolo do próprio bootstrap: "Use resume apenas para a tarefa correspondente ao pedido; crie uma se o trabalho for novo."
Cada sessão traz um pedido do usuário escolhido entre K trabalhos distintos (todos começam ativos e continuam ativos).
O agente procura o trabalho na lista do bootstrap (e em active_tasks_omitted, se existir); se acha, faz resume +
checkpoint; se não acha, cria tarefa nova (duplicata, se o trabalho já existia).
Uso: PYTHONPATH=<arvore>/src python3 -P t29_hidden_tasks.py ROTULO OUT.json"""
import json, os, random, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["AI_COORDINATOR_HOME"] = home
from ai_coordinator.api import Coordinator

def session_run(c, proj, goals, rnd, sessions):
    dup = resumed = 0; bytes_ = []
    for _ in range(sessions):
        g = rnd.choice(goals)
        b = c.bootstrap(proj); bytes_.append(len(json.dumps(b, ensure_ascii=False).encode()))
        seen = {t["goal"]: t["id"] for t in b["active_tasks"]}
        for t in b.get("active_tasks_omitted", []):
            seen.setdefault(t["goal"], t["id"])
        if g in seen:
            r = c.resume(seen[g]); t = r["task"]
            c.checkpoint(t["id"], t["revision"], {"summary": f"avanço {resumed}"}); resumed += 1
        else:
            c.new_task(proj, g); dup += 1
    return dup, resumed, bytes_

res = {"tree": sys.argv[1], "runs": []}
for K in (4, 8, 9, 12, 20, 40):
    for seed in [int(x) for x in os.environ.get("SEEDS", "1,2,3").split(",")]:
        rnd = random.Random(seed * 100 + K)
        proj = tempfile.mkdtemp()
        with Coordinator() as c:
            goals = [f"trabalho {i}: corrigir o módulo {i}" for i in range(K)]
            for g in goals:
                c.new_task(proj, g); time.sleep(0.001)
            dup, resumed, by = session_run(c, proj, goals, rnd, 60)
            active = len(c.store.db.execute("SELECT id FROM tasks WHERE project=? AND status='active'", (str(os.path.realpath(proj)),)).fetchall())
            orphan = c.store.db.execute(
                "SELECT COUNT(*) FROM tasks WHERE project=? AND status='active' AND revision=1", (str(os.path.realpath(proj)),)).fetchone()[0]
        res["runs"].append({"K": K, "seed": seed, "sessions": 60, "duplicates": dup, "resumed": resumed,
                            "active_after": active, "never_resumed_active": orphan,
                            "bootstrap_bytes_p50": sorted(by)[len(by) // 2], "bootstrap_bytes_max": max(by)})
open(sys.argv[2], "w").write(json.dumps(res, indent=1))
for r in res["runs"]: print(r)
