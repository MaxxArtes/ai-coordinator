"""P-G80 (D80-1): no modo estrito, compensar recurso protegido ou irreversivel exige concessao humana assinada."""
import base64
import json
import os
import pwd
import time

import pytest

from ai_coordinator.storage import Store, HumanWorkspaceAccessDenied
from ai_coordinator.resource_ledger import ResourceState
from ai_coordinator import human_authority as ha


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.delenv("AI_COORDINATOR_ROLE", raising=False)
    monkeypatch.delenv("AI_COORDINATOR_HUMAN_GRANT", raising=False)
    s = Store(tmp_path / "root")
    proj = tmp_path / "proj"
    proj.mkdir()
    t = s.new(str(proj), "objetivo")
    s.create_plan_revision(t["id"], nodes=[{"node_id": "a", "title": "A"}], edges=[], summary="A")
    yield s, t["id"], proj, tmp_path, monkeypatch
    s.db.close()


def _res(s, tid, proj, name, **kw):
    f = proj / f"{name}.txt"
    r = s.record_resource_intent(tid, 1, "file", str(f), "create", idempotency_key=name, **kw)
    f.write_text("dado importante")
    s.confirm_resource_applied(r.id)
    return r, f


def _strict(s, tmp_path):
    Ed = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.ed25519")
    ser = pytest.importorskip("cryptography.hazmat.primitives.serialization")
    hk = Ed.Ed25519PrivateKey.generate()
    (s.root / "auth").mkdir(parents=True, exist_ok=True)
    raw = hk.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)
    (s.root / "auth" / "human_ed25519.pub").write_text(base64.b64encode(raw).decode() + "\n")
    owner = pwd.getpwuid(os.getuid()).pw_name

    def grant(ops, projects):
        t0 = time.time()
        b = {"kind": "human_grant", "v": 1, "grant_id": "g80-" + "-".join(ops), "owner": owner, "ops": ops,
             "projects": [str(p.resolve()) for p in projects], "not_before": t0 - 1, "expires": t0 + 3600}
        p = tmp_path / f"{b['grant_id']}-{len(projects)}-{projects[0].name}.json"
        p.write_text(json.dumps({"body": b, "sig": base64.b64encode(hk.sign(ha.canon(b))).decode()}))
        return str(p)
    return grant


def _compensate(s, rid, **kw):
    s.prepare_resource_compensation(rid, authorized=True, **kw)
    return s.apply_resource_compensation_step(rid, authorized=True, **kw)


def test_operacao_nova_e_conhecida():
    assert ha.OP_RESOURCE_COMPENSATE == "resource_compensate"
    assert ha.OP_RESOURCE_COMPENSATE in ha.KNOWN_OPS


def test_fora_do_modo_estrito_nada_muda(env):
    s, tid, proj, tmp, mp = env
    r, f = _res(s, tid, proj, "a", requires_authorization=True)
    assert _compensate(s, r.id).status == ResourceState.COMPENSATED
    assert not f.exists()


def test_estrito_sem_concessao_recusa(env):
    s, tid, proj, tmp, mp = env
    r, f = _res(s, tid, proj, "a", requires_authorization=True)
    _strict(s, tmp)
    with pytest.raises(HumanWorkspaceAccessDenied):
        s.prepare_resource_compensation(r.id, authorized=True)
    with pytest.raises(HumanWorkspaceAccessDenied):
        s.apply_resource_compensation_step(r.id, authorized=True)
    assert f.exists()
    assert s.list_resources(tid)[0].status == ResourceState.APPLIED


def test_estrito_com_concessao_aceita(env):
    s, tid, proj, tmp, mp = env
    r, f = _res(s, tid, proj, "a", requires_authorization=True)
    g = _strict(s, tmp)([ha.OP_RESOURCE_COMPENSATE], [proj])
    assert _compensate(s, r.id, human_grant=g).status == ResourceState.COMPENSATED
    assert not f.exists()


def test_concessao_pela_variavel_de_ambiente(env):
    s, tid, proj, tmp, mp = env
    r, f = _res(s, tid, proj, "a", requires_authorization=True)
    mp.setenv("AI_COORDINATOR_HUMAN_GRANT", _strict(s, tmp)([ha.OP_RESOURCE_COMPENSATE], [proj]))
    assert _compensate(s, r.id).status == ResourceState.COMPENSATED


def test_concessao_de_outro_projeto_ou_outra_operacao_recusa(env):
    s, tid, proj, tmp, mp = env
    r, f = _res(s, tid, proj, "a", requires_authorization=True)
    grant = _strict(s, tmp)
    outro = tmp / "outro"
    outro.mkdir()
    for g in (grant([ha.OP_RESOURCE_COMPENSATE], [outro]), grant([ha.OP_DAG_APPROVE], [proj])):
        with pytest.raises(HumanWorkspaceAccessDenied):
            _compensate(s, r.id, human_grant=g)
    assert f.exists()


def test_recurso_irreversivel_tambem_exige(env):
    s, tid, proj, tmp, mp = env
    r, f = _res(s, tid, proj, "a", compensable=False)
    _strict(s, tmp)
    with pytest.raises(HumanWorkspaceAccessDenied):
        s.prepare_resource_compensation(r.id, authorized=True)
    assert f.exists()


def test_recurso_comum_no_modo_estrito_nao_pede_concessao(env):
    s, tid, proj, tmp, mp = env
    r, f = _res(s, tid, proj, "a")
    _strict(s, tmp)
    assert _compensate(s, r.id).status == ResourceState.COMPENSATED
    s2, f2 = _res(s, tid, proj, "b")
    s.prepare_resource_compensation(s2.id)
    assert s.apply_resource_compensation_step(s2.id).status == ResourceState.COMPENSATED


def test_worker_continua_recusado_mesmo_com_concessao(env):
    s, tid, proj, tmp, mp = env
    r, f = _res(s, tid, proj, "a", requires_authorization=True)
    g = _strict(s, tmp)([ha.OP_RESOURCE_COMPENSATE], [proj])
    mp.setenv("AI_COORDINATOR_ROLE", "worker")
    with pytest.raises(HumanWorkspaceAccessDenied):
        _compensate(s, r.id, human_grant=g)
    assert f.exists()


def test_recurso_ja_compensado_continua_idempotente(env):
    s, tid, proj, tmp, mp = env
    r, f = _res(s, tid, proj, "a", requires_authorization=True)
    _compensate(s, r.id)
    _strict(s, tmp)
    assert s.apply_resource_compensation_step(r.id, authorized=True).status == ResourceState.COMPENSATED
