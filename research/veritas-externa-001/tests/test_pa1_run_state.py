"""Testes do patch P-A1 (estado terminal imutável, sem replay, sem escrita após cancelamento).
Rodar com PYTHONPATH=<arvore>/src. Na árvore sem patch, todos devem falhar (controle negativo)."""
import tempfile, pytest
from ai_coordinator.storage import Store, RunState

@pytest.fixture
def run():
    s = Store(tempfile.mkdtemp(prefix="pa1-"))
    t = s.new(project=tempfile.mkdtemp(prefix="pa1p-"), goal="g", mirror=False)
    rid, folder, _ = s.reserve(t["id"], "review", "x", 10)
    return s, rid

def st(s, rid):
    return dict(s.db.execute("SELECT * FROM runs WHERE id=?", (rid,)).fetchone())

def _complete(s, rid, path="A.md"):
    s.transition_run(rid, RunState.STARTING); s.transition_run(rid, RunState.RUNNING)
    s.confirm_exit(rid, exit_code=0, output_path=path)

def test_confirm_exit_replay_divergente_recusado(run):
    s, rid = run; _complete(s, rid)
    with pytest.raises(ValueError):
        s.confirm_exit(rid, exit_code=0, output_path="B.md")
    assert st(s, rid)["output_path"] == "A.md"

def test_confirm_exit_replay_identico_idempotente(run):
    s, rid = run; _complete(s, rid)
    rev = st(s, rid)["revision"]
    s.confirm_exit(rid, exit_code=0, output_path="A.md")
    assert st(s, rid)["revision"] == rev

def test_update_run_nao_revive_terminal(run):
    s, rid = run; _complete(s, rid)
    with pytest.raises(ValueError):
        s.update_run(rid, status=RunState.RUNNING)
    assert st(s, rid)["status"] == RunState.COMPLETE

def test_update_run_nao_reescreve_saida_terminal(run):
    s, rid = run; _complete(s, rid)
    with pytest.raises(ValueError):
        s.update_run(rid, output_path="C.md")

def test_update_run_contabilidade_permitida_em_terminal(run):
    s, rid = run; _complete(s, rid)
    s.update_run(rid, attempts="[]", pid=None, process_create_time=None)

def test_revisao_nao_pode_ser_rebaixada(run):
    s, rid = run
    with pytest.raises(ValueError):
        s.update_run(rid, revision=1)

def test_transicao_a_partir_de_terminal_recusada(run):
    s, rid = run; s.transition_run(rid, RunState.STARTING); s.transition_run(rid, RunState.FAILED)
    for to in (RunState.FAILED, RunState.INTERRUPTED, RunState.RUNNING):
        with pytest.raises(ValueError):
            s.transition_run(rid, to)

def test_heartbeat_em_terminal_recusado(run):
    s, rid = run; s.transition_run(rid, RunState.STARTING); s.transition_run(rid, RunState.FAILED)
    with pytest.raises(ValueError):
        s.record_heartbeat(rid)

def test_cancelado_nao_vira_interrompido(run):
    s, rid = run
    s.begin_worker_attempt(rid, client="c", model="m")
    s.transition_run(rid, RunState.RUNNING, pid=999999, process_create_time=1)
    s.request_cancel(rid)
    s.update_run(rid, pid=None, process_create_time=None)
    s.reconcile()
    assert st(s, rid)["status"] == RunState.CANCELLED
    with pytest.raises(ValueError):
        s.update_run(rid, status=RunState.INTERRUPTED)
    with pytest.raises(ValueError):
        s.confirm_exit(rid, exit_code=0, output_path="r.md")
    assert st(s, rid)["status"] == RunState.CANCELLED

def test_update_run_status_passa_pela_maquina(run):
    s, rid = run
    with pytest.raises(ValueError):
        s.update_run(rid, status=RunState.COMPLETE)  # reserved -> complete é inválido
