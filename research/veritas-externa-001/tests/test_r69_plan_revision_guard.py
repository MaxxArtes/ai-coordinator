"""P-R69 (D69-1): trocar o plano ativo direto segue as regras de ativar uma proposta."""
import base64
import json
import os
import pwd
import time

import pytest

from ai_coordinator.storage import Store, HumanWorkspaceAccessDenied
from ai_coordinator.dag import UnauthorizedOverrideError

NODES_A = [{"node_id": "a", "title": "A"}]
NODES_X = [{"node_id": "x", "title": "X"}]


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.delenv("AI_COORDINATOR_ROLE", raising=False)
    monkeypatch.delenv("AI_COORDINATOR_HUMAN_GRANT", raising=False)
    s = Store(tmp_path / "root")
    yield s
    s.db.close()


def _task(store, tmp_path):
    d = tmp_path / "proj"
    d.mkdir(exist_ok=True)
    t = store.new(str(d), "objetivo")
    return t["id"] if isinstance(t, dict) else t.id


def _active_nodes(store, tid):
    rev = store.get_plan_revision(tid)
    return rev.revision, sorted(rev.nodes.keys())


def test_primeira_revisao_continua_livre(store, tmp_path):
    tid = _task(store, tmp_path)
    store.create_plan_revision(tid, NODES_A, [], "R1")
    assert _active_nodes(store, tid) == (1, ["a"])


def test_worker_nao_cria_revisao(store, tmp_path, monkeypatch):
    tid = _task(store, tmp_path)
    monkeypatch.setenv("AI_COORDINATOR_ROLE", "worker")
    with pytest.raises(HumanWorkspaceAccessDenied):
        store.create_plan_revision(tid, NODES_A, [], "R1")


def test_troca_direta_com_invariante_exige_token(store, tmp_path):
    tid = _task(store, tmp_path)
    store.create_plan_revision(tid, NODES_A, [], "R1")
    store.create_invariant(tid, "suite", required=True, invariant_id="inv-r69")
    with pytest.raises(UnauthorizedOverrideError):
        store.create_plan_revision(tid, NODES_X, [], "troca")
    with pytest.raises(UnauthorizedOverrideError):
        store.create_plan_revision(tid, NODES_X, [], "troca", admin_token="falso")
    assert _active_nodes(store, tid) == (1, ["a"])
    store.create_plan_revision(tid, NODES_X, [], "troca", admin_token=store.admin_token)
    assert _active_nodes(store, tid) == (2, ["x"])


def test_troca_direta_sem_invariante_fora_do_modo_estrito(store, tmp_path):
    tid = _task(store, tmp_path)
    store.create_plan_revision(tid, NODES_A, [], "R1")
    store.create_invariant(tid, "opcional", required=False, invariant_id="inv-opt")
    store.create_plan_revision(tid, NODES_X, [], "troca")
    assert _active_nodes(store, tid) == (2, ["x"])


def test_ativacao_de_proposta_aprovada_nao_muda(store, tmp_path):
    tid = _task(store, tmp_path)
    store.create_plan_revision(tid, NODES_A, [], "R1")
    prop = store.propose_trajectory(tid, 1, NODES_X, [], reason="rota")
    store.resolve_trajectory_proposal(prop.id, "approved")
    store.activate_trajectory_proposal(prop.id)
    assert _active_nodes(store, tid) == (2, ["x"])


def _strict(store, tmp_path):
    Ed = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.ed25519")
    ser = pytest.importorskip("cryptography.hazmat.primitives.serialization")
    from ai_coordinator import human_authority as ha
    hk = Ed.Ed25519PrivateKey.generate()
    (store.root / "auth").mkdir(parents=True, exist_ok=True)
    raw = hk.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)
    (store.root / "auth" / "human_ed25519.pub").write_text(base64.b64encode(raw).decode() + "\n")
    owner = pwd.getpwuid(os.getuid()).pw_name

    def grant(ops, projects):
        t0 = time.time()
        b = {"kind": "human_grant", "v": 1, "grant_id": "g-" + "-".join(ops), "owner": owner, "ops": ops,
             "projects": projects, "not_before": t0 - 1, "expires": t0 + 3600}
        p = tmp_path / f"{b['grant_id']}.json"
        p.write_text(json.dumps({"body": b, "sig": base64.b64encode(hk.sign(ha.canon(b))).decode()}))
        return str(p)
    return grant


def test_modo_estrito_exige_concessao_para_trocar(store, tmp_path):
    tid = _task(store, tmp_path)
    store.create_plan_revision(tid, NODES_A, [], "R1")
    grant = _strict(store, tmp_path)
    proj = str((tmp_path / "proj").resolve())
    with pytest.raises(HumanWorkspaceAccessDenied):
        store.create_plan_revision(tid, NODES_X, [], "troca")
    with pytest.raises(HumanWorkspaceAccessDenied):
        store.create_plan_revision(tid, NODES_X, [], "troca", human_grant=grant(["human_workspace"], [proj]))
    store.create_plan_revision(tid, NODES_X, [], "troca", human_grant=grant(["dag_approve"], [proj]))
    assert _active_nodes(store, tid) == (2, ["x"])


def test_modo_estrito_primeira_revisao_nao_pede_concessao(store, tmp_path):
    _strict(store, tmp_path)
    tid = _task(store, tmp_path)
    store.create_plan_revision(tid, NODES_A, [], "R1")
    assert _active_nodes(store, tid) == (1, ["a"])


def test_ativacao_com_invariante_verificado_continua_sem_token(store, tmp_path):
    import uuid
    from ai_coordinator.invariants import InvariantEvaluation
    tid = _task(store, tmp_path)
    store.create_plan_revision(tid, NODES_A, [], "R1")
    store.create_invariant(tid, "suite", required=True, invariant_id="inv-ok")
    store.record_invariant_evaluation(InvariantEvaluation(id=str(uuid.uuid4()), task_id=tid, plan_revision=1,
                                                          invariant_id="inv-ok", status="pass", verified=True))
    prop = store.propose_trajectory(tid, 1, NODES_X, [], reason="rota")
    store.resolve_trajectory_proposal(prop.id, "approved")
    store.activate_trajectory_proposal(prop.id)
    assert _active_nodes(store, tid) == (2, ["x"])
