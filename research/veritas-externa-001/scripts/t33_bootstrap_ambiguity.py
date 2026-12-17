"""DUET-033 · ataque ao P-C29: objetivos longos com prefixo comum e mais tarefas que o teto de 50.
Coordenador real (api.Coordinator, SQLite temporário) + agente SIMULADO que casa o pedido com a lista do bootstrap:
item inteiro igual ao pedido, ou item cortado ("...") cujo começo é o começo do pedido.
Política "first": havendo vários candidatos, retoma o primeiro (risco de gravar na tarefa errada).
Política "careful": havendo vários, abre cada um com resume para ler o objetivo inteiro (custo extra, sem erro).
Mede: duplicatas, checkpoints na tarefa errada, resumes extras, bytes do bootstrap.
Uso: PYTHONPATH=<arvore>/src python3 -P t33_bootstrap_ambiguity.py ROTULO OUT.json"""
import json, os, random, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["AI_COORDINATOR_HOME"] = home
from ai_coordinator.api import Coordinator

FILL = "revisar consultas, validar totais contra a planilha de referência e registrar as diferenças encontradas"
SHARED = "Corrigir o relatório mensal consolidado de vendas por filial no painel comercial e conferir a carga noturna, filial "
SCEN = {
    "S1_long_distinct": (20, lambda i: f"trabalho {i}: {FILL}"),
    "S2_shared_prefix": (20, lambda i: f"{SHARED}{i:02d}"),
    "S3_beyond_cap": (70, lambda i: f"trabalho {i}: corrigir o módulo {i}"),
}

def candidates(b, g):
    items = list(b["active_tasks"]) + list(b.get("active_tasks_omitted", []))
    out = []
    for t in items:
        lg = t["goal"]
        if lg == g or (lg.endswith("...") and g.startswith(lg[:-3])):
            out.append(t["id"])
    return out

def run(c, proj, goals, rnd, sessions, policy, truth):
    dup = wrong = extra = ok = 0; by = []
    for _ in range(sessions):
        g = rnd.choice(goals)
        b = c.bootstrap(proj); by.append(len(json.dumps(b, ensure_ascii=False).encode()))
        cand = candidates(b, g)
        tid = None
        if len(cand) == 1:
            tid = cand[0]
        elif len(cand) > 1:
            if policy == "first":
                tid = cand[0]
            else:
                for x in cand:
                    extra += 1
                    if c.resume(x)["task"]["goal"] == g:
                        tid = x; break
        if tid is None:
            truth[c.new_task(proj, g)["id"]] = g; dup += 1; continue
        t = c.resume(tid)["task"]
        c.checkpoint(t["id"], t["revision"], {"summary": "avanço"})
        if truth.get(t["id"]) != g: wrong += 1
        else: ok += 1
    return {"duplicates": dup, "wrong_task_checkpoints": wrong, "correct": ok, "extra_resumes": extra,
            "bootstrap_bytes_p50": sorted(by)[len(by) // 2], "bootstrap_bytes_max": max(by)}

res = {"tree": sys.argv[1], "runs": []}
for name, (K, mk) in SCEN.items():
    for policy in ("first", "careful"):
        for seed in [int(x) for x in os.environ.get("SEEDS", "1,2,3").split(",")]:
            rnd = random.Random(seed * 1000 + K)
            proj = tempfile.mkdtemp()
            with Coordinator() as c:
                goals = [mk(i) for i in range(K)]; truth = {}
                for g in goals:
                    truth[c.new_task(proj, g)["id"]] = g; time.sleep(0.001)
                r = run(c, proj, goals, rnd, 60, policy, truth)
            r.update({"scenario": name, "K": K, "policy": policy, "seed": seed}); res["runs"].append(r)
open(sys.argv[2], "w").write(json.dumps(res, indent=1))
agg = {}
for r in res["runs"]:
    k = (r["scenario"], r["policy"]); a = agg.setdefault(k, [0, 0, 0, 0, r["bootstrap_bytes_p50"]])
    a[0] += r["duplicates"]; a[1] += r["wrong_task_checkpoints"]; a[2] += r["extra_resumes"]; a[3] += r["correct"]
for k, a in agg.items(): print(k, "dup", a[0], "wrong", a[1], "extra_resume", a[2], "ok", a[3], "bytes", a[4])
