"""E1: per-call cost and process count, subprocess hook vs persistent service (physical, Linux)."""
import json, os, socket, statistics, subprocess, sys, tempfile, time
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]
REPO = HERE.parents[1]
OBS = REPO / "scripts/integratio/claude_tool_observer.py"
PY = sys.executable
TOOLS = ["Read", "Grep", "Edit", "Bash", "mcp__coord__workspace_read_lines", "Glob"]


def make_repo(path, n):
    os.makedirs(path, exist_ok=True)
    subprocess.run(["git", "init", "-q", path], check=True)
    for i in range(n):
        d = os.path.join(path, f"pkg{i % 20}"); os.makedirs(d, exist_ok=True)
        Path(d, f"m{i}.py").write_text(f"x = {i}\n" * 20)
    subprocess.run(["git", "-C", path, "add", "-A"], check=True)
    subprocess.run(["git", "-C", path, "-c", "user.email=a@b", "-c", "user.name=t", "commit", "-qm", "init"], check=True)


def stats(sock):
    s = socket.socket(socket.AF_UNIX); s.connect(sock); s.sendall(b'{"stats":1}\n')
    return json.loads(s.makefile().readline())


def start(tmp, git="none", repo=None):
    sock = os.path.join(tmp, f"h{git}.sock")
    args = [PY, "-I", str(HERE / "proto/hookd.py"), "--sock", sock, "--log", os.path.join(tmp, f"d{git}.jsonl"), "--git", git]
    if repo: args += ["--repo", repo]
    p = subprocess.Popen(args, stdout=subprocess.PIPE, text=True); p.stdout.readline()
    return p, sock


GIT_WRAPPER = r'''
import subprocess, sys, runpy
repo = sys.argv.pop(1)
subprocess.run(["git","-C",repo,"rev-parse","HEAD"],capture_output=True,check=True)
subprocess.run(["git","-C",repo,"status","--porcelain"],capture_output=True,check=True)
sys.argv[0] = sys.argv[1]; del sys.argv[1]
runpy.run_path(sys.argv[0], run_name="__main__")
'''


def bench(cmd, n, tmp):
    times, outs = [], []
    for i in range(n):
        payload = json.dumps({"tool_name": TOOLS[i % len(TOOLS)], "session_id": "s", "tool_use_id": f"t{i}",
                              "tool_input": {"file_path": "x"}}).encode()
        t = time.perf_counter()
        r = subprocess.run(cmd, input=payload, capture_output=True)
        times.append((time.perf_counter() - t) * 1000)
        outs.append((r.returncode, r.stdout.strip()))
    times.sort()
    return {"median_ms": round(statistics.median(times), 2), "p95_ms": round(times[int(0.95 * n) - 1], 2),
            "mean_ms": round(statistics.mean(times), 2)}, outs


def main(outdir, n=200):
    res = {"python": sys.version.split()[0], "n_per_variant": n, "rows": []}
    with tempfile.TemporaryDirectory() as tmp:
        for size in (200, 2000):
            repo = os.path.join(tmp, f"repo{size}"); make_repo(repo, size)
            wrap = os.path.join(tmp, "wrap.py"); Path(wrap).write_text(GIT_WRAPPER)
            log = os.path.join(tmp, "obs.jsonl")
            variants = [("S0 subprocesso, só decisão", [PY, "-I", str(OBS), "--log", log, "--mode", "mediated"], None, 1, 0),
                        ("S1 subprocesso + Git síncrono", [PY, "-I", wrap, repo, str(OBS), "--log", log, "--mode", "mediated"], None, 3, 0)]
            ref = None
            m, _ = bench(["/bin/true"], n, tmp)
            res["rows"].append({"variant": "P piso: criar /bin/true", "files": size, "procs_per_call": 1, **m})
            for name, cmd, _, procs, _ in variants:
                m, outs = bench(cmd, n, tmp)
                ref = ref or outs
                res["rows"].append({"variant": name, "files": size, "procs_per_call": procs, **m})
            cbin = os.path.join(tmp, "hook_client")
            subprocess.run(["gcc", "-O2", "-o", cbin, str(HERE / "proto/hook_client.c")], check=True)
            for git, client in (("none", "py"), ("sync", "py"), ("stat_cache", "py"), ("none", "c"), ("stat_cache", "c")):
                d, sock = start(tmp, git, repo)
                try:
                    cmd = ([PY, "-I", "-S", str(HERE / "proto/hook_client.py"), sock, "mediated"] if client == "py"
                           else [cbin, sock, "mediated"])
                    m, outs = bench(cmd, n, tmp)
                    st = stats(sock)
                finally:
                    d.terminate(); d.wait()
                same = sum(1 for a, b in zip(ref, outs) if a == b)
                res["rows"].append({"variant": f"D-{git} serviço persistente, cliente {client}", "files": size,
                                    "procs_per_call": round(1 + st["git_spawns"] / n, 2), "same_output_as_S0": f"{same}/{n}",
                                    "daemon_rss_kb": st["rss_kb"], **m})
            # in-process lower bound
            sys.path.insert(0, str(HERE / "proto")); import hookd
            g = hookd.GitState(repo, "stat_cache"); t = time.perf_counter()
            for i in range(n): hookd.decide(TOOLS[i % 6], "mediated"); g.snapshot()
            res["rows"].append({"variant": "I stat_cache dentro do processo (piso)", "files": size, "procs_per_call": 0,
                                "mean_ms": round((time.perf_counter() - t) * 1000 / n, 3)})
    Path(outdir, "e1_bench.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    for r in res["rows"]: print(r)


if __name__ == "__main__":
    main(sys.argv[1])
