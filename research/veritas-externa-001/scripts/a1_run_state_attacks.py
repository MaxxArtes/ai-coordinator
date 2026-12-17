"""Frente A, bateria A1: ataques à máquina de estados de execução (runs).

Uso: PYTHONPATH=<arvore>/src python3 -I a1_run_state_attacks.py <rotulo> [saida.json]
Cada caso devolve violated=True quando a invariante foi quebrada no código testado.
Invariantes:
  I1 estado terminal é imutável (COMPLETE/FAILED/CANCELLED/INTERRUPTED não mudam de status nem de saída)
  I2 nenhuma escrita de resultado depois de cancelamento confirmado
  I3 revisão é monotônica (CAS não pode ser reaproveitado)
  I4 confirmação de saída não pode ser repetida (replay)
"""
import json, os, sys, tempfile, time
sys.path = [p for p in sys.path if p not in ("", ".")]
from ai_coordinator.storage import Store, RunState

def mk_run(s, d):
    task = s.new(project=tempfile.mkdtemp(prefix="vxproj-"), goal="tarefa adversarial", mirror=False)
    tid = task["id"] if isinstance(task, dict) else task
    run_id, folder, _ = s.reserve(tid, "review", "x", 10)
    return tid, run_id, folder

def status(s, rid):
    return dict(s.db.execute("SELECT * FROM runs WHERE id=?", (rid,)).fetchone())

def case_replay_confirm_exit():
    s, d = Store(tempfile.mkdtemp(prefix="vxA1-")), None
    d = str(s.root)
    _, rid, folder = mk_run(s, d)
    s.transition_run(rid, RunState.STARTING); s.transition_run(rid, RunState.RUNNING)
    s.confirm_exit(rid, exit_code=0, output_path="A.md")
    before = status(s, rid)
    err = None
    try:
        s.confirm_exit(rid, exit_code=0, output_path="B_forjado.md")
    except Exception as e:
        err = type(e).__name__
    after = status(s, rid)
    return {"case": "I4_replay_confirm_exit", "violated": after["output_path"] != before["output_path"],
            "before": before["output_path"], "after": after["output_path"], "error": err}

def case_terminal_overwrite_update_run():
    s = Store(tempfile.mkdtemp(prefix="vxA1-")); d = str(s.root)
    _, rid, _ = mk_run(s, d)
    s.transition_run(rid, RunState.STARTING); s.transition_run(rid, RunState.RUNNING)
    s.confirm_exit(rid, exit_code=0, output_path="A.md")
    err = None
    try:
        s.update_run(rid, status=RunState.RUNNING)
    except Exception as e:
        err = type(e).__name__
    return {"case": "I1_update_run_revives_terminal", "violated": status(s, rid)["status"] != RunState.COMPLETE,
            "after": status(s, rid)["status"], "error": err}

def case_revision_rollback():
    s = Store(tempfile.mkdtemp(prefix="vxA1-")); d = str(s.root)
    _, rid, _ = mk_run(s, d)
    r1 = status(s, rid)["revision"]
    s.transition_run(rid, RunState.STARTING)
    stale = r1  # um ator antigo guardou esta revisão
    err = None
    try:
        s.update_run(rid, revision=r1)  # rebaixa a revisão
        s.transition_run(rid, RunState.RUNNING, expected_revision=stale)  # CAS antigo volta a valer
        ok = True
    except Exception as e:
        err = type(e).__name__; ok = False
    return {"case": "I3_revision_rollback_reenables_stale_cas", "violated": ok, "error": err}

def case_cancel_gap_then_result():
    """Simula o laço do CLI: cancelamento pedido durante a tentativa; entre a limpeza do pid e o
    confirm_exit o reconcile confirma CANCELLED; o CLI escreve result.md e chama confirm_exit(0);
    a exceção cai no except BaseException que grava INTERRUPTED via update_run."""
    s = Store(tempfile.mkdtemp(prefix="vxA1-")); d = str(s.root)
    _, rid, folder = mk_run(s, d)
    s.begin_worker_attempt(rid, client="c", model="m")
    s.transition_run(rid, RunState.RUNNING, pid=999999, process_create_time=1)
    s.request_cancel(rid)
    # finally do CLI: limpa identidade do worker
    s.update_run(rid, pid=None, process_create_time=None)
    rec = s.reconcile()  # owner (este processo) vivo; worker ausente -> CANCELLED
    st_after_reconcile = status(s, rid)["status"]
    out = folder / "result.md"; out.write_text("resultado escrito apos cancelamento")
    final = None; err = None
    try:
        s.confirm_exit(rid, exit_code=0, output_path=str(out))
    except BaseException as e:
        err = type(e).__name__
        s.update_run(rid, status=RunState.INTERRUPTED, ended="x", pid=None, error="Coordenador interrompido")
    final = status(s, rid)
    return {"case": "I1_I2_cancel_gap", "violated": st_after_reconcile == RunState.CANCELLED and final["status"] != RunState.CANCELLED,
            "after_reconcile": st_after_reconcile, "final": final["status"], "result_written": out.exists(), "error": err}

def case_cancel_never_stops_worker():
    """Cancelamento com worker vivo: nada no laço consulta o pedido; a saída 0 vira COMPLETE."""
    s = Store(tempfile.mkdtemp(prefix="vxA1-")); d = str(s.root)
    _, rid, _ = mk_run(s, d)
    s.begin_worker_attempt(rid, client="c", model="m")
    s.transition_run(rid, RunState.RUNNING, pid=os.getpid())
    s.request_cancel(rid)
    s.reconcile()  # worker "vivo": continua CANCEL_REQUESTED
    s.confirm_exit(rid, exit_code=0, output_path="r.md")
    st = status(s, rid)["status"]
    return {"case": "I2_cancel_requested_then_complete", "violated": st == RunState.COMPLETE, "final": st,
            "note": "por projeto (saida normal concorrente), mas nenhum componente encerra o worker"}

def case_heartbeat_after_terminal():
    s = Store(tempfile.mkdtemp(prefix="vxA1-")); d = str(s.root)
    _, rid, _ = mk_run(s, d)
    s.transition_run(rid, RunState.STARTING); s.transition_run(rid, RunState.FAILED)
    r = status(s, rid)["revision"]; err = None
    try:
        s.record_heartbeat(rid)
    except Exception as e:
        err = type(e).__name__
    return {"case": "I1_heartbeat_after_terminal", "violated": status(s, rid)["revision"] != r, "error": err}

CASES = [case_replay_confirm_exit, case_terminal_overwrite_update_run, case_revision_rollback,
         case_cancel_gap_then_result, case_cancel_never_stops_worker, case_heartbeat_after_terminal]

if __name__ == "__main__":
    label = sys.argv[1]
    res = []
    for c in CASES:
        try:
            r = c()
        except Exception as e:
            r = {"case": c.__name__, "violated": None, "harness_error": f"{type(e).__name__}: {e}"}
        r["tree"] = label; res.append(r); print(json.dumps(r, ensure_ascii=False))
    if len(sys.argv) > 2:
        json.dump(res, open(sys.argv[2], "w"), ensure_ascii=False, indent=1)
