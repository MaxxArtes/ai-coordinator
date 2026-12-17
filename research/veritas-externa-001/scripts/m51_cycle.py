"""DUET-051: tempo de parede de um ciclo de sessão real do CLI (7 comandos), alternando árvores.
Uso: m51_cycle.py OUT REPS TREE1 TREE2 ..."""
import json, os, statistics, subprocess, sys, tempfile, time
from pathlib import Path
OUT, REPS, TREES = sys.argv[1], int(sys.argv[2]), sys.argv[3:]
def cli(tree, root, *a):
    env = {**os.environ, "PYTHONPATH": str(Path(tree) / "src")}
    t = time.perf_counter(); p = subprocess.run([sys.executable, "-m", "ai_coordinator", "--root", str(root), *a], capture_output=True, text=True, env=env, timeout=60)
    return time.perf_counter() - t, p
res = {"reps": REPS, "trees": {}}
with tempfile.TemporaryDirectory() as td:
    setups = {}
    for tr in TREES:
        root, proj = Path(td) / Path(tr).name / "root", Path(td) / Path(tr).name / "proj"; proj.mkdir(parents=True)
        _, p = cli(tr, root, "new", "--project", str(proj), "--goal", "medir partida do cli"); t = json.loads(p.stdout)
        ck = Path(td) / f"{Path(tr).name}.ck.json"; ck.write_text(json.dumps({"summary": "medição", "next_step": "seguir"}))
        cat = sorted(json.loads(cli(tr, root, "routes")[1].stdout))[0]
        setups[tr] = (root, proj, t, ck, cat); res["trees"][tr] = {"cycle_s": [], "per_cmd": {}}
    for r in range(REPS):
        for tr in (TREES if r % 2 == 0 else TREES[::-1]):
            root, proj, t, ck, cat = setups[tr]
            cmds = {"bootstrap": ["bootstrap", "--project", str(proj)], "resume": ["resume", "--task", t["id"]],
                    "context": ["context", "--project", str(proj)], "routes": ["routes"], "plan": ["plan", "--category", cat],
                    "new": ["new", "--project", str(proj), "--goal", "outra"],
                    "checkpoint": ["checkpoint", "--task", t["id"], "--revision", str(t["revision"]), "--file", str(ck)]}
            tot = 0
            for k, a in cmds.items():
                dt, p = cli(tr, root, *a)
                if k == "checkpoint":
                    assert p.returncode == 0, p.stderr; t = json.loads(p.stdout); setups[tr] = (root, proj, t, ck, cat)
                else:
                    assert p.returncode == 0, (k, p.stderr[-300:])
                res["trees"][tr]["per_cmd"].setdefault(k, []).append(dt); tot += dt
            res["trees"][tr]["cycle_s"].append(tot)
for tr, v in res["trees"].items():
    v["cycle_ms_median"] = round(statistics.median(v["cycle_s"]) * 1000, 1)
    v["per_cmd_ms_median"] = {k: round(statistics.median(x) * 1000, 1) for k, x in v["per_cmd"].items()}
    print(tr, v["cycle_ms_median"], v["per_cmd_ms_median"])
json.dump(res, open(OUT, "w"), indent=1)
