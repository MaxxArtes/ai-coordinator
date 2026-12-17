"""DUET-052 (distribuído): dois agentes usando o mesmo diretório de dados a partir de namespaces de PID
diferentes (contêiner, devcontainer, WSL, outra máquina com pasta compartilhada).
Medição física: Linux real, `unshare --pid --fork --mount-proc` (precisa de root), SQLite real no mesmo disco.
Uso: e52_pid_namespace.py TREE OUT.json        (orquestrador)
     e52_pid_namespace.py --act ACT ROOT [ARGS] (interno)"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path

def act(kind, root, *a):
    sys.path = [p for p in sys.path if p not in ("", ".")]
    from ai_coordinator.storage import Store, RunState
    from ai_coordinator.process import ProcessSupervisor
    s = Store(root)
    if kind == "hold":                    # agente 1: reserva e roda um worker real (sleep) supervisionado por ele
        proj = Path(root).parent / "proj"; proj.mkdir(exist_ok=True)
        t = s.new(project=str(proj), goal="tarefa compartilhada", mirror=False); tid = t["id"]
        rid, _, _ = s.reserve(tid, "review", "x", 10)
        w = subprocess.Popen(["sleep", "40"])
        ident = ProcessSupervisor.capture_identity(w.pid)
        s.transition_run(rid, RunState.STARTING)
        s.transition_run(rid, RunState.RUNNING, pid=w.pid, process_create_time=ident.create_time_ns)
        print(json.dumps({"task": tid, "run": rid, "worker_pid": w.pid, "ns": os.readlink("/proc/self/ns/pid")}), flush=True)
        go = Path(root).parent / "finish"
        while not go.exists(): time.sleep(0.05)
        w.terminate(); w.wait()
        try:
            r = s.transition_run(rid, RunState.COMPLETE, exit_code=0, output_path="resultado.md"); fin = {"ok": True, "status": r["status"]}
        except Exception as e:
            fin = {"ok": False, "error": str(e)[:200]}
        print(json.dumps({"finish": fin}), flush=True)
    elif kind == "peer":                  # agente 2: retoma a tarefa (como `resume`) e tenta reservar
        tid, rid = a
        out = {"ns": os.readlink("/proc/self/ns/pid")}
        s.resume(tid)
        out["status_after_resume"] = s.db.execute("SELECT status FROM runs WHERE id=?", (rid,)).fetchone()[0]
        try:
            nrid, _, _ = s.reserve(tid, "review", "y", 10); out["second_reserve"] = nrid
        except Exception as e:
            out["second_reserve"] = None; out["reserve_error"] = str(e)[:160]
        out["active_runs"] = [dict(r) for r in s.db.execute("SELECT id,status FROM runs WHERE task_id=? ORDER BY started", (tid,))]
        print(json.dumps(out))

def scenario(tree, holder_ns, peer_ns, label):
    env = {**os.environ, "PYTHONPATH": str(Path(tree) / "src")}
    base = Path(tempfile.mkdtemp(prefix=f"vx52-{label}-")); root = base / "root"
    wrap = lambda ns: (["unshare", "--pid", "--fork", "--mount-proc"] if ns == "novo" else [])
    me = [sys.executable, "-P", os.path.abspath(__file__), "--act"]
    h = subprocess.Popen(wrap(holder_ns) + me + ["hold", str(root)], env=env, stdout=subprocess.PIPE, text=True)
    first = json.loads(h.stdout.readline())
    p = subprocess.run(wrap(peer_ns) + me + ["peer", str(root), first["task"], first["run"]], env=env, capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr[-800:]
    peer = json.loads(p.stdout.strip().splitlines()[-1])
    (base / "finish").touch()
    fin = json.loads(h.stdout.readline())["finish"]; h.wait(timeout=30)
    worker_alive_during = True  # o worker (sleep 40) só é encerrado depois do passo do agente 2
    dup = peer["second_reserve"] is not None
    res = {"label": label, "holder_ns": holder_ns, "peer_ns": peer_ns, "same_ns": first["ns"] == peer["ns"],
           "status_after_peer_resume": peer["status_after_resume"], "second_reserve_accepted": dup,
           "reserve_error": peer.get("reserve_error"), "holder_finish": fin, "runs": peer["active_runs"],
           "violation_live_run_marked_interrupted": peer["status_after_resume"] == "interrupted" and worker_alive_during,
           "violation_duplicate_worker": dup}
    print(json.dumps({k: res[k] for k in ("label", "same_ns", "status_after_peer_resume", "second_reserve_accepted", "holder_finish")}, ensure_ascii=False))
    return res

if __name__ == "__main__":
    if sys.argv[1] == "--act":
        act(sys.argv[2], sys.argv[3], *sys.argv[4:]); sys.exit(0)
    tree, out = sys.argv[1], sys.argv[2]; reps = int(sys.argv[3]) if len(sys.argv) > 3 else 3
    allr = []
    for i in range(reps):
        for hn, pn, lab in (("host", "host", "E1_controle_mesmo_ns"), ("host", "novo", "E2_agente2_em_conteiner"),
                            ("novo", "host", "E3_agente1_em_conteiner"), ("novo", "novo", "E4_conteineres_distintos")):
            allr.append(scenario(tree, hn, pn, f"{lab}_r{i}"))
    summ = {}
    for r in allr:
        k = r["label"].rsplit("_r", 1)[0]; v = summ.setdefault(k, {"n": 0, "marked_interrupted": 0, "duplicate_reserve": 0, "holder_result_lost": 0})
        v["n"] += 1; v["marked_interrupted"] += r["violation_live_run_marked_interrupted"]; v["duplicate_reserve"] += r["violation_duplicate_worker"]
        v["holder_result_lost"] += not r["holder_finish"]["ok"]
    json.dump({"tree": tree, "kernel": os.uname().release, "summary": summ, "runs": allr}, open(out, "w"), indent=1, ensure_ascii=False)
    print(json.dumps(summ, ensure_ascii=False, indent=1))
