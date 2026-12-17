"""P-B82 (D82-1, D82-2): com plano de voo, recurso de arquivo fica dentro dos caminhos autorizados; a copia de
seguranca e conferida antes de escrever; pre_hash informado confere com o disco."""
import hashlib

import pytest

from ai_coordinator.storage import Store
from ai_coordinator.mission import UnauthorizedPathError
from ai_coordinator.resource_ledger import ResourceConflictError, ResourceLedgerError, ResourceState


def _plan(tid, allowed):
    return {"task_id": tid, "goal": "g", "acceptance_criteria": ["c"], "allowed_paths": allowed,
            "budget": {"max_steps": 50, "max_elapsed_seconds": 3600, "max_uncheckpointed_steps": 50,
                       "max_worker_calls": 50}, "mandatory_landing_checks": []}


def _h(b):
    return hashlib.sha256(b).hexdigest()


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.delenv("AI_COORDINATOR_ROLE", raising=False)
    tmp_path = tmp_path.resolve()
    proj = tmp_path / "proj"
    proj.mkdir()
    fora = tmp_path / "home"
    fora.mkdir()
    s = Store(tmp_path / "root")
    t = s.new(str(proj), "objetivo")
    s.create_plan_revision(t["id"], nodes=[{"node_id": "a", "title": "A"}], edges=[], summary="A")
    yield s, t["id"], proj, fora
    s.db.close()


def test_com_plano_recurso_fora_e_recusado(env):
    s, tid, proj, fora = env
    s.set_flight_plan(_plan(tid, [str(proj)]))
    alvo = fora / "alvo.txt"
    alvo.write_text("do usuario")
    with pytest.raises(UnauthorizedPathError):
        s.record_resource_intent(tid, 1, "file", str(alvo), "create", idempotency_key="k")
    assert s.list_resources(tid) == []


def test_com_plano_recurso_dentro_e_aceito_inclusive_relativo(env):
    s, tid, proj, fora = env
    s.set_flight_plan(_plan(tid, ["."]))
    r = s.record_resource_intent(tid, 1, "file", str(proj / "novo.txt"), "create", idempotency_key="k")
    assert r.status == ResourceState.INTENT_RECORDED


def test_sem_plano_comportamento_do_projeto_continua(env):
    s, tid, proj, fora = env
    r = s.record_resource_intent(tid, 1, "file", str(fora / "x.txt"), "create", idempotency_key="k")
    assert r.status == ResourceState.INTENT_RECORDED


def test_recurso_externo_nao_e_afetado_pelo_plano(env):
    s, tid, proj, fora = env
    s.set_flight_plan(_plan(tid, [str(proj)]))
    r = s.record_resource_intent(tid, 1, "external", "api://pedido/1", "create", idempotency_key="k")
    assert r.status == ResourceState.INTENT_RECORDED
    # identificador externo com cara de caminho absoluto fora do projeto tambem nao e arquivo
    r2 = s.record_resource_intent(tid, 1, "external", "/fila/pedido/2", "create", idempotency_key="k2")
    assert r2.status == ResourceState.INTENT_RECORDED


def test_pre_hash_informado_errado_e_recusado(env):
    s, tid, proj, fora = env
    f = proj / "a.txt"
    f.write_text("original")
    with pytest.raises(ResourceLedgerError):
        s.record_resource_intent(tid, 1, "file", str(f), "modify", idempotency_key="k",
                                 pre_hash=_h(b"outra coisa"), metadata={"backup_content": "outra coisa"})
    r = s.record_resource_intent(tid, 1, "file", str(f), "modify", idempotency_key="k2",
                                 pre_hash=_h(b"original"), metadata={"backup_content": "original"})
    assert r.pre_hash == _h(b"original")


def _modificar(s, tid, f, meta):
    r = s.record_resource_intent(tid, 1, "file", str(f), "modify", idempotency_key="k", metadata=meta)
    f.write_text("versao do worker")
    s.confirm_resource_applied(r.id, post_hash=_h(b"versao do worker"))
    s.prepare_resource_compensation(r.id)
    return r


def test_copia_que_nao_confere_nao_e_escrita(env):
    s, tid, proj, fora = env
    f = proj / "a.txt"
    f.write_text("original")
    r = _modificar(s, tid, f, {"backup_content": "conteudo trocado"})
    with pytest.raises(ResourceConflictError):
        s.apply_resource_compensation_step(r.id)
    assert f.read_text() == "versao do worker"


def test_copia_que_confere_restaura(env):
    s, tid, proj, fora = env
    f = proj / "a.txt"
    f.write_text("original")
    r = _modificar(s, tid, f, {"backup_content": "original"})
    assert s.apply_resource_compensation_step(r.id).status == ResourceState.COMPENSATED
    assert f.read_text() == "original"


def test_backup_path_que_nao_confere_nao_e_copiado(env):
    s, tid, proj, fora = env
    f = proj / "a.txt"
    f.write_text("original")
    falso = fora / "segredo.txt"
    falso.write_text("segredo de outro lugar")
    r = _modificar(s, tid, f, {"backup_path": str(falso)})
    with pytest.raises(ResourceConflictError):
        s.apply_resource_compensation_step(r.id)
    assert f.read_text() == "versao do worker"


def test_copia_automatica_do_ledger_continua_funcionando(env):
    s, tid, proj, fora = env
    f = proj / "a.txt"
    f.write_text("original")
    r = _modificar(s, tid, f, None)
    assert s.apply_resource_compensation_step(r.id).status == ResourceState.COMPENSATED
    assert f.read_text() == "original"
