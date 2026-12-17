"""P-K79 (DUET-079): soma de verificacao do objetivo e do snapshot de cada tarefa. Um byte trocado que continua
texto valido deixa de passar sem aviso; tarefas antigas (sem soma) continuam legiveis e ganham soma no proximo checkpoint."""
import sqlite3

import pytest

from ai_coordinator.storage import Store, StoreIntegrityError


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    monkeypatch.delenv("AI_COORDINATOR_ROLE", raising=False)
    proj = tmp_path / "proj"; proj.mkdir()
    s = Store(tmp_path / "root")
    t = s.new(str(proj), "objetivo de teste", mirror=False)
    t = s.checkpoint(t["id"], t["revision"], {"next_step": "passo alfa"})
    yield s, t, tmp_path
    s.db.close()


def _soma(s, ident):
    return s.db.execute("SELECT content_sha256 FROM tasks WHERE id=?", (ident,)).fetchone()[0]


def test_fluxo_normal_grava_soma_e_le(ctx):
    s, t, _ = ctx
    assert _soma(s, t["id"])
    t2 = s.checkpoint(t["id"], t["revision"], {"next_step": "passo beta"})
    assert s.task(t["id"])["snapshot"]["next_step"] == "passo beta"
    assert t2["revision"] == t["revision"] + 1


def test_snapshot_alterado_e_detectado(ctx):
    s, t, _ = ctx
    s.db.execute("UPDATE tasks SET snapshot=replace(snapshot,'alfa','alfb') WHERE id=?", (t["id"],)); s.db.commit()
    with pytest.raises(StoreIntegrityError) as e:
        s.task(t["id"])
    assert e.value.task_id == t["id"]


def test_objetivo_alterado_e_detectado(ctx):
    s, t, _ = ctx
    s.db.execute("UPDATE tasks SET goal='objetivo de tesse' WHERE id=?", (t["id"],)); s.db.commit()
    with pytest.raises(StoreIntegrityError):
        s.task(t["id"])


def test_soma_errada_com_conteudo_intacto_e_detectada(ctx):
    s, t, _ = ctx
    s.db.execute("UPDATE tasks SET content_sha256=? WHERE id=?", ("0" * 64, t["id"])); s.db.commit()
    with pytest.raises(StoreIntegrityError):
        s.task(t["id"])


def test_tarefa_antiga_sem_soma_continua_legivel_e_ganha_soma(ctx):
    s, t, _ = ctx
    s.db.execute("UPDATE tasks SET content_sha256=NULL WHERE id=?", (t["id"],)); s.db.commit()
    v = s.task(t["id"])
    assert v["snapshot"]["next_step"] == "passo alfa"
    s.checkpoint(t["id"], v["revision"], {"next_step": "passo gama"})
    assert _soma(s, t["id"])
    assert s.task(t["id"])["snapshot"]["next_step"] == "passo gama"


def test_resultado_nao_expoe_a_coluna(ctx):
    s, t, _ = ctx
    assert "content_sha256" not in s.task(t["id"])


def test_banco_antigo_ganha_a_coluna_ao_abrir(ctx):
    s, t, tmp_path = ctx
    if sqlite3.sqlite_version_info < (3, 35, 0):
        pytest.skip("DROP COLUMN pede SQLite 3.35")
    s.db.execute("ALTER TABLE tasks DROP COLUMN content_sha256"); s.db.commit(); s.db.close()
    s2 = Store(tmp_path / "root")
    try:
        cols = {r[1] for r in s2.db.execute("PRAGMA table_info(tasks)")}
        assert "content_sha256" in cols
        assert s2.task(t["id"])["snapshot"]["next_step"] == "passo alfa"
    finally:
        s2.db.close()


def test_tarefa_recem_criada_ja_tem_soma(tmp_path, monkeypatch):
    monkeypatch.delenv("AI_COORDINATOR_ROLE", raising=False)
    proj = tmp_path / "proj"; proj.mkdir()
    s = Store(tmp_path / "root")
    try:
        t = s.new(str(proj), "objetivo sem checkpoint", mirror=False)
        assert _soma(s, t["id"])
        s.db.execute("UPDATE tasks SET goal='objetivo sem checkpoinu' WHERE id=?", (t["id"],)); s.db.commit()
        with pytest.raises(StoreIntegrityError):
            s.task(t["id"])
    finally:
        s.db.close()
