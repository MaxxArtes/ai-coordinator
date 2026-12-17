"""P-S84 (D84-1, D84-2) e P-R84 (D84-3): a copia informada nao e mutilada pela limpeza de segredos, as copias ficam
so para o dono e somem depois da compensacao; a pasta do coordenador fica so para o dono."""
import json
import os

import pytest

from ai_coordinator.storage import Store
from ai_coordinator.resource_ledger import ResourceState

SEGREDO = "API_KEY=sk-live-abcdef1234567890abcd\nDEBUG=1\n"
posix = pytest.mark.skipif(os.name != "posix", reason="permissoes POSIX")


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.delenv("AI_COORDINATOR_ROLE", raising=False)
    monkeypatch.delenv("AI_COORDINATOR_SHARED_ROOT", raising=False)
    tmp_path = tmp_path.resolve()
    proj = tmp_path / "proj"
    proj.mkdir()
    s = Store(tmp_path / "root")
    t = s.new(str(proj), "objetivo")
    s.create_plan_revision(t["id"], nodes=[{"node_id": "a", "title": "A"}], edges=[], summary="A")
    yield s, t["id"], proj, tmp_path
    s.db.close()


def _meta(s, rid):
    return json.loads(s.db.execute("SELECT metadata FROM resource_ledger WHERE id=?", (rid,)).fetchone()[0] or "{}")


def _mod(s, tid, f, meta):
    r = s.record_resource_intent(tid, 1, "file", str(f), "modify", idempotency_key="k", metadata=meta)
    f.write_text("versao do worker\n")
    s.confirm_resource_applied(r.id)
    s.prepare_resource_compensation(r.id)
    return r


def test_copia_informada_com_segredo_restaura_exato(env):
    s, tid, proj, _ = env
    f = proj / ".env"
    f.write_text(SEGREDO)
    r = _mod(s, tid, f, {"backup_content": SEGREDO})
    assert s.apply_resource_compensation_step(r.id).status == ResourceState.COMPENSATED
    assert f.read_text() == SEGREDO


def test_copia_informada_nao_fica_nos_metadados(env):
    s, tid, proj, _ = env
    f = proj / ".env"
    f.write_text(SEGREDO)
    r = s.record_resource_intent(tid, 1, "file", str(f), "modify", idempotency_key="k",
                                 metadata={"backup_content": SEGREDO})
    md = _meta(s, r.id)
    assert "backup_content" not in md
    assert md.get("backup_path") and open(md["backup_path"]).read() == SEGREDO


@posix
def test_copias_so_para_o_dono(env):
    s, tid, proj, _ = env
    f = proj / ".env"
    f.write_text(SEGREDO)
    r = s.record_resource_intent(tid, 1, "file", str(f), "modify", idempotency_key="k",
                                 metadata={"backup_content": SEGREDO})
    bp = _meta(s, r.id)["backup_path"]
    assert os.stat(bp).st_mode & 0o777 == 0o600
    assert os.stat(os.path.dirname(bp)).st_mode & 0o777 == 0o700


def test_copia_automatica_some_depois_da_compensacao(env):
    s, tid, proj, _ = env
    f = proj / "cfg.txt"
    f.write_text(SEGREDO)
    r = _mod(s, tid, f, None)
    bp = _meta(s, r.id)["backup_path"]
    assert os.path.isfile(bp)
    s.apply_resource_compensation_step(r.id)
    assert f.read_text() == SEGREDO
    assert not os.path.exists(bp)


def test_copia_do_chamador_fora_da_pasta_nao_e_apagada(env):
    s, tid, proj, tmp = env
    f = proj / "cfg.txt"
    f.write_text("original\n")
    minha = tmp / "minha_copia.txt"
    minha.write_text("original\n")
    r = _mod(s, tid, f, {"backup_path": str(minha)})
    s.apply_resource_compensation_step(r.id)
    assert f.read_text() == "original\n"
    assert minha.exists()


@posix
def test_restaurar_de_texto_nao_muda_permissao_do_arquivo(env):
    s, tid, proj, _ = env
    f = proj / "cfg.txt"
    f.write_text("original\n")
    os.chmod(f, 0o644)
    r = _mod(s, tid, f, {"backup_content": "original\n"})
    s.apply_resource_compensation_step(r.id)
    assert f.read_text() == "original\n"
    assert os.stat(f).st_mode & 0o777 == 0o644


@posix
def test_pasta_do_coordenador_so_para_o_dono(tmp_path, monkeypatch):
    monkeypatch.delenv("AI_COORDINATOR_SHARED_ROOT", raising=False)
    root = tmp_path / "root"
    root.mkdir(mode=0o755)
    os.chmod(root, 0o755)
    Store(root).db.close()
    assert os.stat(root).st_mode & 0o777 == 0o700


@posix
def test_pasta_compartilhada_de_proposito_continua(tmp_path, monkeypatch):
    monkeypatch.setenv("AI_COORDINATOR_SHARED_ROOT", "1")
    root = tmp_path / "root"
    root.mkdir(mode=0o755)
    os.chmod(root, 0o755)
    Store(root).db.close()
    assert os.stat(root).st_mode & 0o777 == 0o755


@posix
def test_pasta_de_copias_antiga_fica_so_para_o_dono(env):
    s, tid, proj, tmp = env
    antiga = tmp / "root" / "backups"
    antiga.mkdir(mode=0o755)
    os.chmod(antiga, 0o755)
    f = proj / "cfg.txt"
    f.write_text("original\n")
    s.record_resource_intent(tid, 1, "file", str(f), "modify", idempotency_key="k")
    assert os.stat(antiga).st_mode & 0o777 == 0o700
