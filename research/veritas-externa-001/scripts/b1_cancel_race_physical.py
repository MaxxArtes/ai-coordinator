"""Frente A/E, bateria B1: corrida física cancelamento x laço de delegação.

Dois processos do SO no mesmo SQLite (WAL):
  A = réplica fiel da sequência de Store chamada por cli.delegate (main 66b1190 == alpha.2 89f3b4f),
      com um processo filho real (sleep) como worker e 2 candidatos (o 1º falha em ~50%).
  B = operador: em instante aleatório chama request_cancel e depois reconcile a cada ~2 ms
      (equivale a outro agente chamando resume_task pelo MCP).
Uso: PYTHONPATH=<arvore>/src python3 -P b1_cancel_race_physical.py <rotulo> <trials> <seed> [--cli-fix] > out.jsonl
--cli-fix reproduz o laço corrigido proposto (patch P-A1, parte CLI): consulta o cancelamento
antes de cada tentativa e antes de escrever o resultado, e só grava INTERRUPTED se a execução
ainda estiver ativa.
"""
import json, os, random, subprocess, sys, tempfile, time
from multiprocessing import Process
from ai_coordinator.storage import Store, RunState, TERMINAL_RUN_STATES, ACTIVE_RUN_STATES

def emulate_cli(root, tid, rid, folder, seed, cli_fix):
    rnd = random.Random(seed)
    s = Store(root)
    attempts = []; result = ""
    try:
        for idx in range(2):
            if cli_fix and s.db.execute("SELECT status FROM runs WHERE id=?", (rid,)).fetchone()[0] not in (RunState.RESERVED, RunState.STARTING, RunState.RUNNING):
                break
            attempts.append({"i": idx})
            s.begin_worker_attempt(rid, client="c", model="m", attempts=json.dumps(attempts))
            proc = subprocess.Popen(["sleep", f"{rnd.uniform(0.02, 0.08):.3f}"])
            try:
                s.transition_run(rid, to_status=RunState.RUNNING, pid=proc.pid, process_create_time=None)
                s.record_heartbeat(rid)
                proc.wait()
                s.record_heartbeat(rid)
                ok = (idx == 1) or rnd.random() < 0.5
                s.update_run(rid, usage="{}")
                if not ok:
                    raise RuntimeError("falha do candidato")
                result = "resultado"
                break
            except (OSError, ValueError, RuntimeError):
                result = ""
            finally:
                if proc.poll() is None: proc.kill()
                s.update_run(rid, attempts=json.dumps(attempts), pid=None, process_create_time=None)
                time.sleep(rnd.uniform(0, 0.01))  # pausa real entre finally e o próximo passo
        if result:
            if cli_fix:
                st = s.db.execute("SELECT status FROM runs WHERE id=?", (rid,)).fetchone()[0]
                if st not in (RunState.RESERVED, RunState.STARTING, RunState.RUNNING):  # igual ao _run_still_wanted do patch
                    return
            out = folder / "result.md"
            if cli_fix == "v11":  # P-A1.1: parcial -> confirmar -> publicar
                part = folder / "result.md.partial"; part.write_text(result)
                time.sleep(rnd.uniform(0, 0.01))
                try:
                    s.confirm_exit(rid, exit_code=0, output_path=str(out))
                except ValueError:
                    part.unlink(missing_ok=True); raise
                os.replace(part, out); return
            out.write_text(result)
            time.sleep(rnd.uniform(0, 0.01))  # mesma pausa real entre escrever e confirmar
            s.confirm_exit(rid, exit_code=0, output_path=str(out))
            return
        s.confirm_exit(rid, exit_code=1, error="falhou")
    except BaseException:
        if cli_fix:
            st = s.db.execute("SELECT status FROM runs WHERE id=?", (rid,)).fetchone()[0]
            if st in TERMINAL_RUN_STATES:
                return
        s.update_run(rid, status=RunState.INTERRUPTED, ended="x", pid=None, error="Coordenador interrompido")

def operator(root, rid, seed):
    rnd = random.Random(seed * 7 + 1)
    s = Store(root)
    time.sleep(rnd.uniform(0, 0.15))
    try:
        s.request_cancel(rid)
    except ValueError:
        return
    t_end = time.time() + 0.3
    while time.time() < t_end:
        try:
            s.reconcile()
        except Exception:
            pass
        time.sleep(0.002)

def trial(seed, cli_fix):
    root = tempfile.mkdtemp(prefix="vxB1-")
    s = Store(root)
    t = s.new(project=tempfile.mkdtemp(prefix="vxproj-"), goal="corrida", mirror=False)
    rid, folder, _ = s.reserve(t["id"], "review", "x", 10)
    a = Process(target=emulate_cli, args=(root, t["id"], rid, folder, seed, cli_fix))
    b = Process(target=operator, args=(root, rid, seed))
    a.start(); b.start(); a.join(30); b.join(30)
    ev = [dict(r) for r in s.db.execute("SELECT from_status,to_status,event_type FROM run_events WHERE run_id=? ORDER BY id", (rid,))]
    final = s.db.execute("SELECT status FROM runs WHERE id=?", (rid,)).fetchone()[0]
    terminal_left = [e for e in ev if e["from_status"] in TERMINAL_RUN_STATES]
    cancelled_seen = any(e["to_status"] == RunState.CANCELLED for e in ev)
    cancel_req = any(e["to_status"] == RunState.CANCEL_REQUESTED for e in ev)
    # resultado escrito depois de CANCELLED confirmado?
    out = folder / "result.md"
    written_after_cancel = False
    if out.exists() and cancelled_seen:
        written_after_cancel = True
    return {"seed": seed, "final": final, "cancel_requested": cancel_req, "cancelled_confirmed": cancelled_seen,
            "terminal_overwrites": len(terminal_left), "result_written_after_cancelled": written_after_cancel,
            "events": [e["to_status"] for e in ev]}

if __name__ == "__main__":
    label, n, seed0 = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    fix = "v11" if "--cli-fix-v11" in sys.argv else ("--cli-fix" in sys.argv)
    for i in range(n):
        r = trial(seed0 * 100000 + i, fix); r["tree"] = label; r["cli_fix"] = fix
        print(json.dumps(r), flush=True)
