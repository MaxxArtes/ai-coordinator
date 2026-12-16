"""E3: cost per decision (physical measurement on this host)."""
import json, platform, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "proto"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import e1_corpus as E

res = {"python": platform.python_version(), "machine": platform.machine(), "runs": []}
for rep in range(3):
    row = {}
    p = E.world(); sid = E.setup(p); p.s.sessions[sid].calls_left = 10**9
    n = 20000
    t = time.perf_counter_ns()
    for _ in range(n): p.decide(E.read(sid))
    row["read_allow_us"] = (time.perf_counter_ns() - t) / n / 1000
    t = time.perf_counter_ns()
    for _ in range(n): p.decide(E.read(sid, path="../x"))
    row["read_deny_us"] = (time.perf_counter_ns() - t) / n / 1000
    t = time.perf_counter_ns()
    for _ in range(n):
        a = p.issue_approval(sid, "pr-comment", "resumo", 15.0, True); p.decide(E.send(sid, a))
    row["approve_and_send_us"] = (time.perf_counter_ns() - t) / n / 1000
    t = time.perf_counter_ns()
    for _ in range(n): p.decide(E.native("Read", "mediated"))
    row["native_us"] = (time.perf_counter_ns() - t) / n / 1000
    res["runs"].append({k: round(v, 2) for k, v in row.items()})
Path(sys.argv[1], "e3_latency.json").write_text(json.dumps(res, indent=1))
print(res)
