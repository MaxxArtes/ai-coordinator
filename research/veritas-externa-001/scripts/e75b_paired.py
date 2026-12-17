"""DUET-075b · Comparação pareada: árvore base x árvore com P-L75, rodadas intercaladas.
Uso: python3 e75b_paired.py BASE PROTO N OUT.json
Mede: importar ai_coordinator.storage; CLI `context`; CLI `resume`; CLI `step` (grava). Mediana, quartis e diferença pareada.
"""
import json, os, statistics, subprocess, sys, tempfile, time
base, proto, n, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
trees = {"base": base, "proto": proto}
work = tempfile.mkdtemp(prefix="e75b-")
proj = os.path.join(work, "proj"); os.makedirs(proj)
def env(t): return {"PATH": "/usr/bin:/bin", "PYTHONPATH": os.path.join(trees[t], "src"), "AI_COORDINATOR_ROLE": "coordinator"}
def cli(t, root, *a):
    return subprocess.run([sys.executable, "-P", "-m", "ai_coordinator.cli", "--root", root, *a], env=env(t), cwd="/tmp", capture_output=True, text=True)
roots, tasks = {}, {}
for t in trees:
    roots[t] = os.path.join(work, "root_" + t)
    r = cli(t, roots[t], "new", "--project", proj, "--goal", "e75b")
    tasks[t] = json.loads(r.stdout)["id"]
cmds = {
    "import_storage": lambda t: subprocess.run([sys.executable, "-P", "-c", "import ai_coordinator.storage"], env=env(t), cwd="/tmp", check=True),
    "cli_context": lambda t: cli(t, roots[t], "context", "--project", proj),
    "cli_resume": lambda t: cli(t, roots[t], "resume", "--task", tasks[t]),
    "cli_step": lambda t: cli(t, roots[t], "step", "--task", tasks[t], "--action", "e75b", "--details", "x"),
}
for _ in range(2):
    for c in cmds.values():
        for t in trees: c(t)
res = {c: {t: [] for t in trees} for c in cmds}
for i in range(n):
    order = list(trees) if i % 2 == 0 else list(reversed(list(trees)))
    for c, fn in cmds.items():
        for t in order:
            t0 = time.perf_counter(); r = fn(t); dt = (time.perf_counter() - t0) * 1000
            if hasattr(r, "returncode") and r.returncode != 0: raise SystemExit(f"{c} {t} falhou: {r.stderr[-300:]}")
            res[c][t].append(dt)
summ = {}
for c in cmds:
    b, p = res[c]["base"], res[c]["proto"]
    d = [y - x for x, y in zip(b, p)]
    summ[c] = {"base_mediana_ms": round(statistics.median(b), 1), "proto_mediana_ms": round(statistics.median(p), 1),
               "diferenca_pareada_mediana_ms": round(statistics.median(d), 1),
               "rodadas_proto_mais_rapido": sum(1 for x in d if x < 0), "n": len(d)}
json.dump({"base": base, "proto": proto, "resumo": summ, "bruto": res}, open(out, "w"), ensure_ascii=False, indent=1)
print(json.dumps(summ, ensure_ascii=False, indent=1))
