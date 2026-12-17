"""DUET-056 · Carga mista longa: o coordenador degrada com o tempo?
Um processo, banco em disco (AI_COORDINATOR_HOME temporário) + núcleo de conhecimento em arquivo SQLite próprio.
Laço sorteado (semente fixa): bootstrap 20%, resume+checkpoint 35%, nova tarefa 5% (ativas sobem até ~60),
captura de conhecimento 25%, busca por texto 15%. Mede por janela de W segundos: operações, p50/p95 por tipo,
tamanho dos arquivos do banco, RSS máximo, erros.
Uso: PYTHONPATH=<arvore>/src python3 -P s56_soak.py ROTULO SEGUNDOS JANELA SEED OUT.json"""
import json, os, random, resource, sqlite3, sys, tempfile, time
label, secs, win, seed, out = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
home = tempfile.mkdtemp(prefix="vx56-"); os.environ["AI_COORDINATOR_HOME"] = home
from ai_coordinator.api import Coordinator
from ai_coordinator import knowledge as K
rnd = random.Random(seed)
proj = tempfile.mkdtemp(prefix="vx56p-")
kdb = os.path.join(home, "knowledge_soak.db")
kc_conn = sqlite3.connect(kdb); kc_conn.row_factory = sqlite3.Row
kw = {}
if hasattr(K, "KnowledgeTrust"): kw["default_trust"] = K.KnowledgeTrust.LEGACY
kc = K.UnifiedKnowledgeCore(kc_conn, **kw)
P = K.KnowledgePrincipal("ag", "agent", frozenset({"P1"})); SH = K.KnowledgeVisibility.PROJECT_SHARED
vocab = ["deploy", "porta", "servidor", "testes", "decisão", "migração", "cache", "token", "falha", "rota",
         "banco", "índice", "fila", "worker", "agente", "memória", "custo", "latência", "erro", "backup"]
def du(path):
    t = 0
    for dp, _, fs in os.walk(path):
        for f in fs:
            try: t += os.path.getsize(os.path.join(dp, f))
            except OSError: pass
    return t
def pct(xs, q):
    if not xs: return None
    xs = sorted(xs); return round(xs[min(len(xs) - 1, int(q * len(xs)))] * 1000, 3)
windows = []; errors = {}
t0 = time.time(); nxt = t0 + win; lat = {}
with Coordinator() as c:
    tasks = [c.new_task(proj, f"trabalho {i} " + " ".join(rnd.sample(vocab, 3)))["id"] for i in range(10)]
    ncap = 0
    while time.time() - t0 < secs:
        r = rnd.random(); s = time.perf_counter()
        try:
            if r < 0.20: op = "bootstrap"; c.bootstrap(proj)
            elif r < 0.55:
                op = "checkpoint"; tid = rnd.choice(tasks); cur = c.resume(tid)["task"]
                c.checkpoint(tid, cur["revision"], {"summary": f"passo {rnd.randrange(10**6)} " + " ".join(rnd.sample(vocab, 4))})
            elif r < 0.60:
                op = "new_task"
                if len(tasks) < 60: tasks.append(c.new_task(proj, f"trabalho {len(tasks)} " + " ".join(rnd.sample(vocab, 3)))["id"])
            elif r < 0.85:
                op = "capture"; ncap += 1
                kc.capture(P, "P1", K.KnowledgeKind.OBSERVATION, " ".join(rnd.choice(vocab) for _ in range(rnd.randint(3, 9))) + f" n{ncap}", visibility=SH)
            else:
                op = "find"; kc.find(P, query=" ".join(rnd.sample(vocab, rnd.randint(1, 2))), project_id="P1", limit=20)
        except Exception as e:
            k = f"{op}:{type(e).__name__}:{str(e)[:80]}"; errors[k] = errors.get(k, 0) + 1; continue
        lat.setdefault(op, []).append(time.perf_counter() - s)
        if time.time() >= nxt:
            windows.append({"t": round(time.time() - t0, 1), "ops": sum(len(v) for v in lat.values()),
                            **{f"{k}_p50": pct(v, .5) for k, v in lat.items()}, **{f"{k}_p95": pct(v, .95) for k, v in lat.items()},
                            "n": {k: len(v) for k, v in lat.items()}, "disk_bytes": du(home), "captures": ncap, "tasks": len(tasks),
                            "rss_max_kb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss})
            lat = {}; nxt += win
json.dump({"tree": label, "secs": secs, "seed": seed, "windows": windows, "errors": errors}, open(out, "w"), indent=1)
print(label, len(windows), "janelas", windows[0]["ops"], "->", windows[-1]["ops"], "ops/janela", errors)
