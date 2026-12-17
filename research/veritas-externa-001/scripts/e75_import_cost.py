"""DUET-075 · Quanto do custo de importar ai_coordinator.storage vem dos subsistemas (D32-1)?
Medição física: processos reais, rodadas intercaladas, mediana e quartis.
Uso: python3 e75_import_cost.py <arvore> N OUT.json
A = python vazio; B = só a biblioteca padrão que storage.py importa no topo; C = import ai_coordinator.storage.
C - B é o teto do que carregar subsistemas sob demanda pode economizar (inclui a execução do próprio storage.py, que fica).
"""
import json, os, statistics, subprocess, sys, time
tree, n, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
STD = "import contextlib, dataclasses, datetime, functools, hashlib, hmac, json, os, pathlib, re, secrets, shutil, sqlite3, threading, time, typing, uuid"
V = {"A_vazio": "pass", "B_stdlib_do_storage": STD, "C_storage": "import ai_coordinator.storage"}
env = {"PATH": "/usr/bin:/bin", "PYTHONPATH": os.path.join(tree, "src")}
res = {k: [] for k in V}
for _ in range(3):  # aquecimento (bytecode e cache de disco)
    for code in V.values():
        subprocess.run([sys.executable, "-P", "-c", code], env=env, cwd="/tmp", check=True)
for i in range(n):
    for k, code in V.items():
        t = time.perf_counter(); subprocess.run([sys.executable, "-P", "-c", code], env=env, cwd="/tmp", check=True)
        res[k].append((time.perf_counter() - t) * 1000)
def q(x):
    s = sorted(x); return {"mediana_ms": round(statistics.median(s), 1), "q1": round(s[len(s)//4], 1), "q3": round(s[3*len(s)//4], 1)}
summ = {k: q(v) for k, v in res.items()}
summ["C_menos_B_ms"] = round(summ["C_storage"]["mediana_ms"] - summ["B_stdlib_do_storage"]["mediana_ms"], 1)
# Atribuição por módulo (uma rodada de -X importtime, mediana de 10)
att = {}
for _ in range(10):
    r = subprocess.run([sys.executable, "-P", "-X", "importtime", "-c", "import ai_coordinator.storage"], env=env, cwd="/tmp", capture_output=True, text=True)
    for line in r.stderr.splitlines():
        if "|" not in line or "import time:" not in line: continue
        _, selfus, cum, name = [p.strip() for p in line.replace("import time:", "").split("|")[:1] + line.split("|")]
        if name.startswith("ai_coordinator.") and line.split("|")[2].startswith("   ") is False:
            pass
        if name.startswith("ai_coordinator."):
            att.setdefault(name, []).append(int(cum.strip()) / 1000)
summ["acumulado_por_subsistema_ms"] = {k: round(statistics.median(v), 1) for k, v in sorted(att.items(), key=lambda kv: -statistics.median(kv[1]))}
json.dump({"arvore": tree, "n": n, "resumo": summ, "bruto": res}, open(out, "w"), ensure_ascii=False, indent=1)
print(json.dumps(summ, ensure_ascii=False, indent=1))
