"""DUET-021: custo do Coordinator x execução nativa no fluxo de continuidade (criar tarefa, checkpoint, retomar).
Medição física nesta nuvem (sem agentes reais, sem modelo): tempo de parede, CPU (usuário+sistema via wait4),
RSS máximo, bytes em disco. Árvores: main, alpha.2, main+P-A1+P-A1.1, alpha.2+P-A1+P-A1.1, e nativo (script Python
que grava/le JSON). Ordem das árvores sorteada por semente.
  python3 d21_native_bench.py --seed 1 --reps 30 --out data/d21/s1.json"""
from __future__ import annotations
import argparse, json, os, random, resource, statistics, subprocess, sys, tempfile, time
from pathlib import Path

TREES = {"main": "/home/claude/m", "alpha2": "/home/claude/a2", "main+PA1": "/home/claude/pm", "alpha2+PA1": "/home/claude/a2p"}
if os.environ.get("D21_EXTRA"):
    for kv in os.environ["D21_EXTRA"].split(","):
        k, v = kv.split("=", 1); TREES[k] = v
if os.environ.get("D21_ONLY"):
    TREES = {k: v for k, v in TREES.items() if k in os.environ["D21_ONLY"].split(",")}
NATIVE = r'''
import json, sys, os, uuid
from pathlib import Path
root = Path(sys.argv[1]); op = sys.argv[2]
root.mkdir(parents=True, exist_ok=True)
if op == "new":
    tid = uuid.uuid4().hex[:16]; (root / f"{tid}.json").write_text(json.dumps({"id": tid, "goal": sys.argv[3], "revision": 1, "snapshot": {"summary": ""}}))
    print(json.dumps({"id": tid}))
elif op == "checkpoint":
    p = root / f"{sys.argv[3]}.json"; d = json.loads(p.read_text()); d["snapshot"].update(json.loads(Path(sys.argv[4]).read_text())); d["revision"] += 1
    tmp = p.with_suffix(".tmp"); tmp.write_text(json.dumps(d)); os.replace(tmp, p); print("{}")
elif op == "resume":
    print((root / f"{sys.argv[3]}.json").read_text())
'''


def measure(cmd, env):
    """Uma chamada: tempo de parede e rusage do próprio filho (os.wait4)."""
    with tempfile.TemporaryFile() as fo, tempfile.TemporaryFile() as fe:
        t0 = time.perf_counter()
        p = subprocess.Popen(cmd, stdout=fo, stderr=fe, env=env)
        _, status, ru = os.wait4(p.pid, 0)
        wall = (time.perf_counter() - t0) * 1000
        p.returncode = os.waitstatus_to_exitcode(status)
        fo.seek(0); out = fo.read().decode()
    return out, p.returncode, wall, (ru.ru_utime + ru.ru_stime) * 1000, ru.ru_maxrss


def du(path):
    return sum(f.stat().st_size for f in Path(path).rglob("*") if f.is_file())


def flow(tree, reps, base):
    home = Path(base) / tree.replace("+", "_"); proj = home / "proj"; proj.mkdir(parents=True)
    patch = home / "patch.json"; patch.write_text(json.dumps({"summary": "progresso"}))
    env = dict(os.environ, AI_COORDINATOR_HOME=str(home / "data"))
    walls, cpus, rss, fails = [], [], 0, 0
    for i in range(reps):
        tw = tc = 0.0
        if tree == "native":
            nat = home / "native.py"; nat.write_text(NATIVE)
            cmds = [[sys.executable, "-P", str(nat), str(home / "data"), "new", f"g{i}"]]
        else:
            env["PYTHONPATH"] = TREES[tree] + "/src"
            cmds = [[sys.executable, "-P", "-m", "ai_coordinator", "new", "--project", str(proj), "--goal", f"g{i}"]]
        out, rc, w, c, m = measure(cmds[0], env); tw += w; tc += c; rss = max(rss, m)
        if rc: fails += 1; continue
        tid = json.loads(out)["id"]
        if tree == "native":
            seq = [[sys.executable, "-P", str(nat), str(home / "data"), "checkpoint", tid, str(patch)],
                   [sys.executable, "-P", str(nat), str(home / "data"), "resume", tid]]
        else:
            seq = [[sys.executable, "-P", "-m", "ai_coordinator", "checkpoint", "--task", tid, "--revision", "1", "--file", str(patch)],
                   [sys.executable, "-P", "-m", "ai_coordinator", "resume", "--task", tid]]
        for cmd in seq:
            out, rc, w, c, m = measure(cmd, env); tw += w; tc += c; rss = max(rss, m)
            if rc: fails += 1
        walls.append(tw); cpus.append(tc)
    q = lambda xs, p: round(sorted(xs)[int(p * (len(xs) - 1))], 1) if xs else None
    return dict(flows=len(walls), fails=fails, wall_p50=q(walls, .5), wall_p95=q(walls, .95), wall_sd=round(statistics.pstdev(walls), 1),
                cpu_p50=q(cpus, .5), max_rss_kb=rss, disk_bytes=du(home / "data"))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--seed", type=int, default=1); ap.add_argument("--reps", type=int, default=30)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    order = list(TREES) + ["native"]; random.Random(a.seed).shuffle(order)
    res = {"seed": a.seed, "order": order}
    with tempfile.TemporaryDirectory() as base:
        for t in order:
            res[t] = flow(t, a.reps, base)
    s = json.dumps(res); print(s)
    if a.out: Path(a.out).parent.mkdir(parents=True, exist_ok=True); Path(a.out).write_text(s)


if __name__ == "__main__":
    main()
