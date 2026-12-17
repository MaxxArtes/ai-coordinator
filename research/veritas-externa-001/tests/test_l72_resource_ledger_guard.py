"""P-L72 (D72-1/2/3): worker não retém recurso nem autoriza compensação protegida; compensado não volta a retido."""
import pytest

from ai_coordinator.storage import Store, HumanWorkspaceAccessDenied
from ai_coordinator.resource_ledger import ResourceState


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.delenv("AI_COORDINATOR_ROLE", raising=False)
    s = Store(tmp_path / "root")
    proj = tmp_path / "proj"
    proj.mkdir()
    t = s.new(str(proj), "objetivo")
    s.create_plan_revision(t["id"], nodes=[{"node_id": "a", "title": "A"}], edges=[], summary="A")
    yield s, t["id"], proj, monkeypatch
    s.db.close()


def _res(s, tid, proj, name, **kw):
    f = proj / f"{name}.txt"
    return s.record_resource_intent(tid, 1, "file", str(f), "create", idempotency_key=name, **kw), f


def test_worker_nao_retem_recurso_incerto(env):
    s, tid, proj, mp = env
    r, _ = _res(s, tid, proj, "a")
    s.reconcile_resources(tid)
    mp.setenv("AI_COORDINATOR_ROLE", "worker")
    with pytest.raises(HumanWorkspaceAccessDenied):
        s.retain_resource(r.id)
    assert s.list_resources(tid)[0].status == ResourceState.UNCERTAIN


def test_coordenador_resolve_incerto_retendo(env):
    s, tid, proj, mp = env
    r, _ = _res(s, tid, proj, "a")
    s.reconcile_resources(tid)
    assert s.retain_resource(r.id).status == ResourceState.RETAINED


def test_compensado_nao_volta_a_retido(env):
    s, tid, proj, mp = env
    r, f = _res(s, tid, proj, "a")
    f.write_text("x")
    s.confirm_resource_applied(r.id)
    s.prepare_resource_compensation(r.id)
    s.apply_resource_compensation_step(r.id)
    with pytest.raises(ValueError):
        s.retain_resource(r.id)
    assert s.list_resources(tid)[0].status == ResourceState.COMPENSATED


def test_worker_nao_autoriza_compensacao_protegida(env):
    s, tid, proj, mp = env
    r, f = _res(s, tid, proj, "a", requires_authorization=True)
    f.write_text("dado importante")
    s.confirm_resource_applied(r.id)
    mp.setenv("AI_COORDINATOR_ROLE", "worker")
    with pytest.raises(HumanWorkspaceAccessDenied):
        s.prepare_resource_compensation(r.id, authorized=True)
    with pytest.raises(HumanWorkspaceAccessDenied):
        s.apply_resource_compensation_step(r.id, authorized=True)
    assert f.exists()


def test_coordenador_autoriza_compensacao_protegida(env):
    s, tid, proj, mp = env
    r, f = _res(s, tid, proj, "a", requires_authorization=True)
    f.write_text("dado importante")
    s.confirm_resource_applied(r.id)
    s.prepare_resource_compensation(r.id, authorized=True)
    s.apply_resource_compensation_step(r.id, authorized=True)
    assert not f.exists()
