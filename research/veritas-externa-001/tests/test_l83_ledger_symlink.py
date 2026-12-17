"""P-L83 (D83-1): a compensacao de arquivo nao segue link simbolico plantado depois do registro."""
import os

import pytest

from ai_coordinator import resource_ledger as rl
from ai_coordinator.storage import Store
from ai_coordinator.resource_ledger import ResourceConflictError, ResourceLedgerError, ResourceState

pytestmark = pytest.mark.skipif(os.name != "posix", reason="links simbolicos sem privilegio so em POSIX")


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.delenv("AI_COORDINATOR_ROLE", raising=False)
    tmp_path = tmp_path.resolve()
    proj = tmp_path / "proj"
    (proj / "build").mkdir(parents=True)
    fora = tmp_path / "home"
    fora.mkdir()
    (fora / "out.txt").write_text("original do usuario")
    s = Store(tmp_path / "root")
    t = s.new(str(proj), "objetivo")
    s.create_plan_revision(t["id"], nodes=[{"node_id": "a", "title": "A"}], edges=[], summary="A")
    yield s, t["id"], proj, fora
    s.db.close()


def _trocar_pasta(proj, fora):
    b = proj / "build"
    for f in b.iterdir():
        f.unlink()
    b.rmdir()
    os.symlink(fora, b)


def _compensar(s, rid):
    s.prepare_resource_compensation(rid)
    return s.apply_resource_compensation_step(rid)


def test_create_so_intencao_pasta_trocada_nao_apaga_fora(env):
    s, tid, proj, fora = env
    r = s.record_resource_intent(tid, 1, "file", str(proj / "build" / "out.txt"), "create", idempotency_key="k")
    (proj / "build" / "out.txt").write_text("gerado")
    _trocar_pasta(proj, fora)
    with pytest.raises(ResourceConflictError):
        _compensar(s, r.id)
    assert (fora / "out.txt").read_text() == "original do usuario"


def test_create_confirmado_mesmo_conteudo_nao_apaga_fora(env):
    s, tid, proj, fora = env
    r = s.record_resource_intent(tid, 1, "file", str(proj / "build" / "out.txt"), "create", idempotency_key="k")
    (proj / "build" / "out.txt").write_text("gerado")
    s.confirm_resource_applied(r.id)
    (fora / "out.txt").write_text("gerado")
    _trocar_pasta(proj, fora)
    with pytest.raises(ResourceConflictError):
        _compensar(s, r.id)
    assert (fora / "out.txt").exists()


def test_modify_so_intencao_pasta_trocada_nao_sobrescreve_fora(env):
    s, tid, proj, fora = env
    f = proj / "build" / "out.txt"
    f.write_text("versao antiga")
    r = s.record_resource_intent(tid, 1, "file", str(f), "modify", idempotency_key="k")
    f.write_text("versao do worker")
    _trocar_pasta(proj, fora)
    with pytest.raises(ResourceConflictError):
        _compensar(s, r.id)
    assert (fora / "out.txt").read_text() == "original do usuario"


def test_modify_so_intencao_arquivo_virou_link_nao_sobrescreve_fora(env):
    s, tid, proj, fora = env
    f = proj / "build" / "out.txt"
    f.write_text("versao antiga")
    r = s.record_resource_intent(tid, 1, "file", str(f), "modify", idempotency_key="k")
    f.unlink()
    os.symlink(fora / "out.txt", f)
    with pytest.raises(ResourceConflictError):
        _compensar(s, r.id)
    assert (fora / "out.txt").read_text() == "original do usuario"


def test_create_sem_troca_continua_apagando(env):
    s, tid, proj, fora = env
    f = proj / "build" / "novo.txt"
    r = s.record_resource_intent(tid, 1, "file", str(f), "create", idempotency_key="k")
    f.write_text("gerado")
    s.confirm_resource_applied(r.id)
    assert _compensar(s, r.id).status == ResourceState.COMPENSATED
    assert not f.exists()


def test_modify_sem_troca_restaura_conteudo_e_permissao(env):
    s, tid, proj, fora = env
    f = proj / "build" / "cfg.txt"
    f.write_text("original")
    os.chmod(f, 0o640)
    r = s.record_resource_intent(tid, 1, "file", str(f), "modify", idempotency_key="k")
    bp = (r.metadata or {}).get("backup_path")
    assert bp, "o livro deveria ter feito a copia automatica"
    modo_copia = os.stat(bp).st_mode & 0o777  # lido antes: com P-S84 a copia e apagada depois da compensacao
    f.write_text("versao do worker")
    os.chmod(f, 0o600)
    s.confirm_resource_applied(r.id)
    assert _compensar(s, r.id).status == ResourceState.COMPENSATED
    assert f.read_text() == "original"
    assert (os.stat(f).st_mode & 0o777) == modo_copia == 0o640


def test_apagar_sem_seguir_link_mesmo_se_a_checagem_falhar(env, monkeypatch):
    s, tid, proj, fora = env
    f = proj / "build" / "out.txt"
    r = s.record_resource_intent(tid, 1, "file", str(f), "create", idempotency_key="k")
    f.write_text("gerado")
    _trocar_pasta(proj, fora)
    monkeypatch.setattr(rl, "_path_still_canonical", lambda p: True)  # simula a troca entre a checagem e a acao
    with pytest.raises((ResourceConflictError, ResourceLedgerError)):
        _compensar(s, r.id)
    assert (fora / "out.txt").read_text() == "original do usuario"


def test_escrever_sem_seguir_link_mesmo_se_a_checagem_falhar(env, monkeypatch):
    s, tid, proj, fora = env
    f = proj / "build" / "out.txt"
    f.write_text("versao antiga")
    r = s.record_resource_intent(tid, 1, "file", str(f), "modify", idempotency_key="k",
                                 metadata={"backup_content": "versao antiga"})
    f.unlink()
    os.symlink(fora / "out.txt", f)
    monkeypatch.setattr(rl, "_path_still_canonical", lambda p: True)
    with pytest.raises((ResourceConflictError, ResourceLedgerError)):
        _compensar(s, r.id)
    assert (fora / "out.txt").read_text() == "original do usuario"


def test_restaurar_recria_pasta_apagada(env):
    s, tid, proj, fora = env
    f = proj / "build" / "cfg.txt"
    f.write_text("original")
    r = s.record_resource_intent(tid, 1, "file", str(f), "modify", idempotency_key="k",
                                 metadata={"backup_content": "original"})
    f.unlink()
    (proj / "build").rmdir()
    assert _compensar(s, r.id).status == ResourceState.COMPENSATED
    assert f.read_text() == "original"
