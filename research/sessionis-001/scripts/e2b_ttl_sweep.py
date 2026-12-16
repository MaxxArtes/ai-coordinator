"""SESSIONIS 001 · E2b — varredura de TTL ocioso/absoluto para O5 (mesmo modelo do E2, perda de contexto 10%).
Uso: python3 -I e2b_ttl_sweep.py OUT.json"""
import json, os, statistics, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e2_continuity_sim as E
import e1_attacks as A

rows = []
orig = A.build
for idle in (20, 60, 120, 240):
    for abs_h in (8, 12):
        def build(o, seed, idle=idle, abs_h=abs_h):
            m, g, log = orig(o, seed)
            m.idle_ttl, m.abs_ttl = idle * 60, abs_h * 3600
            return m, g, log
        E.build = build
        for s in range(100):
            x = E.run("O5", 0.1, s); x.update(idle_min=idle, abs_h=abs_h); rows.append(x)
json.dump(rows, open(sys.argv[1], "w"))
print("idle_min,abs_h,prompts_per_100,legit_denials,code_waits")
for idle in (20, 60, 120, 240):
    for abs_h in (8, 12):
        sub = [x for x in rows if x["idle_min"] == idle and x["abs_h"] == abs_h]
        print(f"{idle},{abs_h}," + ",".join(str(round(statistics.mean(x[k] for x in sub), 2)) for k in ("prompts_per_100", "legit_denials", "code_waits")))
