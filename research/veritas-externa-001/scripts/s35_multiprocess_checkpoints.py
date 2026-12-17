"""DUET-035 · estabilidade: P processos (agentes) gravando checkpoints na mesma tarefa e em tarefas próprias, mesmo banco.
Cada processo: abre Coordinator próprio; para cada passo lê (resume) e grava (checkpoint) com a revisão lida,
repetindo se a revisão mudou (até 50 tentativas). Mede: erros de banco travado, outras exceções, tentativas,
gravações aceitas e consistência final (revisão = 1 + gravações aceitas; cada item gravado aparece na lista final).
Uso: PYTHONPATH=<arvore>/src python3 -P s35_multiprocess_checkpoints.py P PASSOS OUT.json"""
import json, multiprocessing as mp, os, sqlite3, sys, tempfile, time
P, STEPS = int(sys.argv[1]), int(sys.argv[2])
def worker(i, home, proj, shared, q):
    os.environ["AI_COORDINATOR_HOME"] = home
    from ai_coordinator.api import Coordinator
    st = {"locked": 0, "other": [], "retries": 0, "ok_shared": 0, "ok_own": 0, "lat": []}
    with Coordinator() as c:
        own = c.new_task(proj, f"tarefa do agente {i}")["id"]
        for s in range(STEPS):
            for tid, key in ((shared, "ok_shared"), (own, "ok_own")):
                for attempt in range(50):
                    t0 = time.perf_counter()
                    try:
                        cur = c.resume(tid)["task"]
                        items = list(cur["snapshot"].get("decisions", []))[-30:] + [f"a{i}s{s}"]
                        c.checkpoint(tid, cur["revision"], {"decisions": items[-40:], "summary": f"a{i}s{s}"})
                        st[key] += 1; st["lat"].append(time.perf_counter() - t0); break
                    except ValueError as e:
                        if "Revisao" in str(e): st["retries"] += 1; continue
                        st["other"].append(str(e)[:120]); break
                    except sqlite3.OperationalError as e:
                        if "locked" in str(e): st["locked"] += 1; continue
                        st["other"].append(str(e)[:120]); break
                    except Exception as e:
                        st["other"].append(type(e).__name__ + ": " + str(e)[:120]); break
    q.put((i, own, st))
if __name__ == "__main__":
    home = tempfile.mkdtemp(); proj = tempfile.mkdtemp(); os.environ["AI_COORDINATOR_HOME"] = home
    from ai_coordinator.api import Coordinator
    with Coordinator() as c: shared = c.new_task(proj, "tarefa compartilhada")["id"]
    q = mp.Queue(); t0 = time.time()
    ps = [mp.Process(target=worker, args=(i, home, proj, shared, q)) for i in range(P)]
    [p.start() for p in ps]; outs = [q.get(timeout=600) for _ in ps]; [p.join() for p in ps]
    wall = time.time() - t0
    with Coordinator() as c:
        sh = c.resume(shared)["task"]; owns = {o: c.resume(o)["task"] for _, o, _ in outs}
    ok_shared = sum(s["ok_shared"] for _, _, s in outs)
    lat = sorted(x for _, _, s in outs for x in s["lat"])
    res = {"P": P, "steps": STEPS, "wall_s": round(wall, 2),
           "accepted_shared": ok_shared, "shared_revision": sh["revision"], "shared_consistent": sh["revision"] == 1 + ok_shared,
           "own_consistent": all(owns[o]["revision"] == 1 + s["ok_own"] for _, o, s in outs),
           "own_lost": sum(STEPS - s["ok_own"] for _, _, s in outs), "shared_lost": P * STEPS - ok_shared,
           "retries": sum(s["retries"] for _, _, s in outs), "locked": sum(s["locked"] for _, _, s in outs),
           "other_errors": [e for _, _, s in outs for e in s["other"]][:10],
           "other_count": sum(len(s["other"]) for _, _, s in outs),
           "lat_p50_ms": round(1000 * lat[len(lat) // 2], 2) if lat else None, "lat_p99_ms": round(1000 * lat[int(len(lat) * .99)], 2) if lat else None}
    json.dump(res, open(sys.argv[3], "w"), indent=1); print(res)
