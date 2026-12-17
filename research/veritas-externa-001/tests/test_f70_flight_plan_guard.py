"""P-F70 (D70-1/D70-2): o plano de voo não é enfraquecido sem token administrativo; worker não define o plano,
não aprova verificação de pouso e não conclui a tarefa."""
import pytest

from ai_coordinator.storage import Store, HumanWorkspaceAccessDenied
from ai_coordinator.dag import UnauthorizedOverrideError


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.delenv("AI_COORDINATOR_ROLE", raising=False)
    s = Store(tmp_path / "root")
    yield s
    s.db.close()


def _fp(tid, base, checks=("integration_suite",), paths=None, steps=50, calls=15):
    return {"task_id": tid, "goal": "suite verde", "acceptance_criteria": ["suite verde"],
            "allowed_paths": paths or [str(base / "src")],
            "budget": {"max_steps": steps, "max_uncheckpointed_steps": 10, "max_worker_calls": calls},
            "mandatory_landing_checks": list(checks)}


def _task(store, tmp_path):
    d = tmp_path / "proj"
    (d / "src").mkdir(parents=True, exist_ok=True)
    t = store.new(str(d), "objetivo")
    tid = t["id"]
    store.set_flight_plan(_fp(tid, d))
    return tid, d


def _complete(store, tid):
    store.checkpoint(tid, store.task(tid)["revision"], {"summary": "fim"}, "complete")


def test_worker_nao_define_plano_de_voo(store, tmp_path, monkeypatch):
    tid, d = _task(store, tmp_path)
    monkeypatch.setenv("AI_COORDINATOR_ROLE", "worker")
    with pytest.raises(HumanWorkspaceAccessDenied):
        store.set_flight_plan(_fp(tid, d, checks=("integration_suite", "lint")))


@pytest.mark.parametrize("kw", [
    {"checks": ()},
    {"paths": "amplia"},
    {"steps": 100000},
    {"calls": 999},
])
def test_enfraquecer_plano_exige_token(store, tmp_path, kw):
    tid, d = _task(store, tmp_path)
    if kw.get("paths") == "amplia":
        kw = {"paths": [str(d / "src"), "/etc"]}
    with pytest.raises(UnauthorizedOverrideError):
        store.set_flight_plan(_fp(tid, d, **kw))
    with pytest.raises(UnauthorizedOverrideError):
        store.set_flight_plan(_fp(tid, d, **kw), admin_token="token-falso")
    assert store.get_flight_plan(tid).mandatory_landing_checks == ["integration_suite"]
    store.set_flight_plan(_fp(tid, d, **kw), admin_token=store.admin_token)


def test_reforcar_plano_e_livre(store, tmp_path):
    tid, d = _task(store, tmp_path)
    (d / "src" / "sub").mkdir()
    store.set_flight_plan(_fp(tid, d, checks=("integration_suite", "lint"), paths=[str(d / "src" / "sub")], steps=10, calls=5))
    store.set_flight_plan(_fp(tid, d, checks=("integration_suite", "lint"), paths=[str(d / "src" / "sub")], steps=10, calls=5))
    assert store.get_flight_plan(tid).budget.max_steps == 10


def test_worker_relata_falha_mas_nao_aprova(store, tmp_path, monkeypatch):
    tid, d = _task(store, tmp_path)
    monkeypatch.setenv("AI_COORDINATOR_ROLE", "worker")
    store.record_landing_check(tid, "integration_suite", "failed", "suite com 3 falhas")
    with pytest.raises(HumanWorkspaceAccessDenied):
        store.record_landing_check(tid, "integration_suite", "passed", "suite inteira aprovada sem nenhuma falha")
    monkeypatch.delenv("AI_COORDINATOR_ROLE")
    with pytest.raises(Exception):
        _complete(store, tid)


def test_worker_nao_conclui_mas_registra_progresso(store, tmp_path, monkeypatch):
    t = store.new(str(tmp_path), "sem plano")
    monkeypatch.setenv("AI_COORDINATOR_ROLE", "worker")
    store.checkpoint(t["id"], store.task(t["id"])["revision"], {"summary": "meio"}, None)
    with pytest.raises(HumanWorkspaceAccessDenied):
        _complete(store, t["id"])
    assert store.task(t["id"])["status"] == "active"


def test_coordenador_conclui_com_pouso_aprovado(store, tmp_path):
    tid, d = _task(store, tmp_path)
    store.record_landing_check(tid, "integration_suite", "passed", "suite inteira aprovada sem nenhuma falha")
    _complete(store, tid)
    assert store.task(tid)["status"] == "complete"
