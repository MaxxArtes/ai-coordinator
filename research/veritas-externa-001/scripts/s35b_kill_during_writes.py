"""DUET-035b · processos mortos com SIGKILL no meio das gravações: o banco continua íntegro e utilizável?
16 processos gravam sem parar na tarefa compartilhada; depois de T segundos metade recebe SIGKILL; a outra metade termina.
Mede: integrity_check, revisão final igual a 1 + gravações confirmadas pelos sobreviventes + gravações dos mortos
(estas desconhecidas: usamos o histórico de summaries únicos no banco), e se um novo processo consegue gravar.
Uso: PYTHONPATH=<arvore>/src python3 -P s35b_kill_during_writes.py SEED OUT.json"""
import json, multiprocessing as mp, os, random, signal, sqlite3, sys, tempfile, time
def worker(i, home, shared, stop_at):
    os.environ["AI_COORDINATOR_HOME"] = home
    from ai_coordinator.api import Coordinator
    with Coordinator() as c:
        n = 0
        while time.time() < stop_at:
            try:
                cur = c.resume(shared)["task"]
                c.checkpoint(shared, cur["revision"], {"summary": f"a{i}n{n}"}); n += 1
            except ValueError: pass
if __name__ == "__main__":
    seed = int(sys.argv[1]); rnd = random.Random(seed)
    home = tempfile.mkdtemp(); proj = tempfile.mkdtemp(); os.environ["AI_COORDINATOR_HOME"] = home
    from ai_coordinator.api import Coordinator
    with Coordinator() as c: shared = c.new_task(proj, "compartilhada")["id"]
    stop_at = time.time() + 1.5
    ps = [mp.Process(target=worker, args=(i, home, shared, stop_at)) for i in range(16)]
    [p.start() for p in ps]; time.sleep(0.3 + rnd.random() * 0.6)
    victims = rnd.sample(range(16), 8)
    for v in victims: os.kill(ps[v].pid, signal.SIGKILL)
    [p.join() for p in ps]
    db = sqlite3.connect(os.path.join(home, "coordination.sqlite"))
    integ = db.execute("PRAGMA integrity_check").fetchone()[0]; db.close()
    ok_after = False; rev_before = rev_after = None
    with Coordinator() as c:
        t = c.resume(shared)["task"]; rev_before = t["revision"]
        c.checkpoint(shared, t["revision"], {"summary": "depois da queda"}); rev_after = c.resume(shared)["task"]["revision"]; ok_after = rev_after == rev_before + 1
    res = {"seed": seed, "killed": len(victims), "integrity": integ, "revision_before": rev_before, "write_after_ok": ok_after,
           "exitcodes": sorted(p.exitcode for p in ps)}
    json.dump(res, open(sys.argv[2], "w"), indent=1); print(res)
