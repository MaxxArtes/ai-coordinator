"""P-C73 (D73-1/2/3): confirmar efeito aplicado só a partir de intenção; worker não resolve incerto; hash precisa conferir."""
import hashlib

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


def test_fluxo_normal_do_worker_continua(env):
    s, tid, proj, mp = env
    r, f = _res(s, tid, proj, "a")
    f.write_text("ok")
    mp.setenv("AI_COORDINATOR_ROLE", "worker")
    rec = s.confirm_resource_applied(r.id)
    assert rec.status == ResourceState.APPLIED
    assert rec.post_hash == hashlib.sha256(b"ok").hexdigest()
    assert s.confirm_resource_applied(r.id).status == ResourceState.APPLIED


def test_worker_nao_resolve_incerto_confirmando(env):
    s, tid, proj, mp = env
    r, f = _res(s, tid, proj, "a")
    f.write_text("ok")
    s.reconcile_resources(tid)
    mp.setenv("AI_COORDINATOR_ROLE", "worker")
    with pytest.raises(HumanWorkspaceAccessDenied):
        s.confirm_resource_applied(r.id)
    assert s.list_resources(tid)[0].status == ResourceState.UNCERTAIN


def test_coordenador_reconcilia_incerto_com_arquivo(env):
    s, tid, proj, mp = env
    r, f = _res(s, tid, proj, "a")
    f.write_text("ok")
    s.reconcile_resources(tid)
    assert s.confirm_resource_applied(r.id).status == ResourceState.APPLIED


def test_incerto_sem_arquivo_nao_vira_aplicado(env):
    s, tid, proj, mp = env
    r, f = _res(s, tid, proj, "a")
    s.reconcile_resources(tid)
    with pytest.raises(ValueError):
        s.confirm_resource_applied(r.id)
    assert s.list_resources(tid)[0].status == ResourceState.UNCERTAIN


def test_compensado_nao_volta_a_aplicado(env):
    s, tid, proj, mp = env
    r, f = _res(s, tid, proj, "a")
    f.write_text("x")
    s.confirm_resource_applied(r.id)
    s.prepare_resource_compensation(r.id)
    s.apply_resource_compensation_step(r.id)
    with pytest.raises(ValueError):
        s.confirm_resource_applied(r.id)
    assert s.list_resources(tid)[0].status == ResourceState.COMPENSATED


def test_hash_declarado_precisa_conferir(env):
    s, tid, proj, mp = env
    r, f = _res(s, tid, proj, "a")
    f.write_text("conteudo real")
    with pytest.raises(ValueError):
        s.confirm_resource_applied(r.id, post_hash="0" * 64)
    assert s.list_resources(tid)[0].status == ResourceState.INTENT_RECORDED
    real = hashlib.sha256(b"conteudo real").hexdigest()
    assert s.confirm_resource_applied(r.id, post_hash=real).post_hash == real


def test_retido_nao_volta_a_aplicado(env):
    s, tid, proj, mp = env
    r, f = _res(s, tid, proj, "a")
    f.write_text("x")
    s.confirm_resource_applied(r.id)
    s.retain_resource(r.id)
    with pytest.raises(ValueError):
        s.confirm_resource_applied(r.id)
    assert s.list_resources(tid)[0].status == ResourceState.RETAINED


def test_compensado_com_arquivo_recriado_nao_volta(env):
    s, tid, proj, mp = env
    r, f = _res(s, tid, proj, "a")
    f.write_text("x")
    s.confirm_resource_applied(r.id)
    s.prepare_resource_compensation(r.id)
    s.apply_resource_compensation_step(r.id)
    f.write_text("recriado por outro processo")
    with pytest.raises(ValueError):
        s.confirm_resource_applied(r.id)
    assert s.list_resources(tid)[0].status == ResourceState.COMPENSATED
