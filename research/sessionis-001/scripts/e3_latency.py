"""SESSIONIS 001 · E3 — custo físico de validação por requisição (µs), leitura sem aprovação, 20.000 chamadas
por opção, 3 repetições. Uso: python3 -I e3_latency.py OUT.json"""
import json, os, statistics, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "proto"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sess as S
from e1_attacks import build, Client
T0 = 1_800_000_000.0
out = []
for o in ["O1", "O2", "O3", "O4", "O5"]:
    for rep in range(3):
        m, g, log = build(o, rep + 1); c = Client(m, o, g); c.login(T0)
        reqs = [c.req("read", {"i": i}, S.READ) for i in range(20000)]
        t = time.perf_counter()
        for i, q in enumerate(reqs):
            m.check(q, T0 + 1 + i * 0.01)
        dt = (time.perf_counter() - t) / len(reqs) * 1e6
        out.append(dict(option=o, rep=rep, us_per_check=round(dt, 2)))
json.dump(out, open(sys.argv[1], "w"))
for o in ["O1", "O2", "O3", "O4", "O5"]:
    v = [x["us_per_check"] for x in out if x["option"] == o]
    print(o, min(v), max(v))
