"""P-I68 (D68-1/D68-2): invariante não pode ser enfraquecido nem movido sem token administrativo; worker não o define."""
import os
import uuid

import pytest

from ai_coordinator.storage import Store, HumanWorkspaceAccessDenied
from ai_coordinator.dag import UnauthorizedOverrideError
from ai_coordinator.invariants import InvariantEvaluation, InvariantOracle


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.delenv("AI_COORDINATOR_ROLE", raising=False)
    s = Store(tmp_path)
    yield s
    s.db.close()


def _task(store, tmp_path, name="p"):
    d = tmp_path / name
    d.mkdir(exist_ok=True)
    t = store.new(str(d), "objetivo " + name)
    return t.id if hasattr(t, "id") else t["id"]


def _status(store, tid):
    r = InvariantOracle().evaluate_revision(tid, 1, store.get_invariants(tid), store.get_invariant_evaluations(tid, plan_revision=1))
    return r.status if isinstance(r.status, str) else r.status.value


def test_worker_nao_registra_invariante(store, tmp_path, monkeypatch):
    tid = _task(store, tmp_path)
    monkeypatch.setenv("AI_COORDINATOR_ROLE", "worker")
    with pytest.raises(HumanWorkspaceAccessDenied):
        store.create_invariant(tid, "x", invariant_id="inv-w")


@pytest.mark.parametrize("change", [
    {"required": False, "require_authenticity_proof": True},
    {"required": True, "require_authenticity_proof": False},
    {"required": True, "require_authenticity_proof": True, "verifier_type": "outro"},
    {"required": True, "require_authenticity_proof": True, "target_artifact": "outro.txt"},
])
def test_enfraquecer_exige_token(store, tmp_path, change):
    tid = _task(store, tmp_path)
    store.create_invariant(tid, "suite", required=True, require_authenticity_proof=True, invariant_id="inv-a")
    with pytest.raises(UnauthorizedOverrideError):
        store.create_invariant(tid, "suite", invariant_id="inv-a", **change)
    inv = store.get_invariants(tid)[0]
    assert inv.required and inv.require_authenticity_proof and inv.verifier_type == "trusted_test_runner"
    assert _status(store, tid) == "unknown"


def test_mover_para_outra_tarefa_exige_token(store, tmp_path):
    t1 = _task(store, tmp_path, "p1")
    t2 = _task(store, tmp_path, "p2")
    store.create_invariant(t1, "suite", required=True, require_authenticity_proof=True, invariant_id="inv-m")
    with pytest.raises(UnauthorizedOverrideError):
        store.create_invariant(t2, "suite", required=True, require_authenticity_proof=True, invariant_id="inv-m")
    assert [i.id for i in store.get_invariants(t1)] == ["inv-m"]
    assert store.get_invariants(t2) == []


def test_reforcar_e_repetir_continuam_livres(store, tmp_path):
    tid = _task(store, tmp_path)
    store.create_invariant(tid, "suite", required=False, invariant_id="inv-r")
    store.create_invariant(tid, "suite", required=True, invariant_id="inv-r")
    store.create_invariant(tid, "suite", required=True, require_authenticity_proof=True, invariant_id="inv-r")
    store.create_invariant(tid, "suite atualizada", required=True, require_authenticity_proof=True, invariant_id="inv-r")
    inv = store.get_invariants(tid)[0]
    assert inv.required and inv.require_authenticity_proof and inv.description == "suite atualizada"


def test_token_administrativo_permite_enfraquecer(store, tmp_path):
    tid = _task(store, tmp_path)
    store.create_invariant(tid, "suite", required=True, require_authenticity_proof=True, invariant_id="inv-t")
    with pytest.raises(UnauthorizedOverrideError):
        store.create_invariant(tid, "suite", required=False, invariant_id="inv-t", admin_token="falso")
    store.create_invariant(tid, "suite", required=False, invariant_id="inv-t", admin_token=store.admin_token)
    assert not store.get_invariants(tid)[0].required


def test_invariante_sem_prova_continua_sem_mudanca(store, tmp_path):
    """Comportamento de antes preservado: sem prova, quem registra a avaliação é confiado (D68-2 fica como observação)."""
    tid = _task(store, tmp_path)
    store.create_invariant(tid, "sem prova", required=True, invariant_id="inv-s")
    store.record_invariant_evaluation(InvariantEvaluation(id=str(uuid.uuid4()), task_id=tid, plan_revision=1,
                                                          invariant_id="inv-s", status="pass", verified=True))
    assert _status(store, tid) == "pass"
