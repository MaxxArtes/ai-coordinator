"""DUET-094 / P-W94: ancora externa da trilha de auditoria de workers e limpeza de segredos.
Todas as chaves e segredos daqui sao inventados."""
import sqlite3
import pytest
from ai_coordinator.storage import Store
from ai_coordinator import worker_audit as _wa
from ai_coordinator.worker_audit import WorkerAuditEventType, sanitize_audit_payload

KEY = "chave-supervisor-INVENTADA-teste-w94-" + "cd" * 12


@pytest.fixture
def store(tmp_path):
    s = Store(root=tmp_path / "coord", supervisor_key=KEY)
    yield s
    s.db.close()


def grava(s, n, inicio=0):
    for i in range(n):
        s.worker_audit.record_event(event_type=WorkerAuditEventType.TOOL_REQUESTED, task_id="t1", run_id="r1",
                                    worker_pid=5000 + inicio + i, details={"step": inicio + i})


def trunca(s, a_partir):
    s.db.execute("DROP TRIGGER IF EXISTS prevent_worker_audit_delete")
    s.db.execute("DROP TRIGGER IF EXISTS prevent_worker_audit_anchor_delete")
    s.db.execute("DELETE FROM worker_audit_log WHERE sequence_number >= ?", (a_partir,))
    s.db.execute("DELETE FROM worker_audit_anchors WHERE last_sequence_number >= ?", (a_partir,))
    s.db.commit()


def linha_da_tabela(s):
    r = s.db.execute("SELECT last_sequence_number,last_chain_hash,anchor_signature,anchored_at FROM worker_audit_anchors ORDER BY id DESC LIMIT 1").fetchone()
    return f"ANCHOR_V1|{r[0]}|{r[1]}|{r[3]}|{r[2]}\n"


def marcadores(s):
    return s.db.execute("SELECT details_json FROM worker_audit_log WHERE event_type='anchor_reconciled'").fetchall()


def test_trilha_limpa_verifica(store):
    grava(store, 8)
    ok, errs = store.worker_audit.verify_integrity()
    assert ok, errs


def test_arquivo_externo_nao_copia_assinatura_da_tabela(store):
    grava(store, 2)
    assert store.worker_audit.anchor_file_path.read_text(encoding="utf-8") != linha_da_tabela(store)


def test_arquivo_forjado_a_partir_da_tabela_e_detectado(store):
    grava(store, 6)
    trunca(store, 4)
    store.worker_audit.anchor_file_path.write_text(linha_da_tabela(store), encoding="utf-8")
    ok, errs = store.worker_audit.verify_integrity()
    assert not ok
    assert any("formato legado" in e for e in errs)


def test_reconcile_recusa_apagar_prova_de_truncamento(store):
    grava(store, 6)
    antes = store.worker_audit.anchor_file_path.read_text(encoding="utf-8")
    trunca(store, 4)
    assert store.worker_audit.reconcile_anchor() is False
    assert store.worker_audit.anchor_file_path.read_text(encoding="utf-8") == antes
    ok, errs = store.worker_audit.verify_integrity()
    assert not ok


def test_reconcile_recusa_divergencia_na_mesma_sequencia(store):
    grava(store, 3)
    a = store.worker_audit
    seq, h, t = 3, "f" * 64, "2026-01-01T00:00:00Z"
    a.anchor_file_path.write_text(f"ANCHOR_V1|{seq}|{h}|{t}|{a._external_anchor_signature(seq, h, t)}\n", encoding="utf-8")
    assert a.reconcile_anchor() is False


def test_reconcile_apos_arquivo_apagado_deixa_marcador(store):
    grava(store, 3)
    store.worker_audit.anchor_file_path.unlink()
    assert store.worker_audit.reconcile_anchor() is True
    m = marcadores(store)
    assert len(m) == 1 and "ausente" in m[0][0]
    ok, errs = store.worker_audit.verify_integrity()
    assert ok, errs


def test_reconcile_sincronizada_nao_deixa_marcador(store):
    grava(store, 2)
    assert store.worker_audit.reconcile_anchor() is True
    assert marcadores(store) == []
    assert store.worker_audit.verify_integrity()[0]


def test_reconcile_de_ancora_defasada_autentica(store):
    grava(store, 1)
    velha = store.worker_audit.anchor_file_path.read_text(encoding="utf-8")
    grava(store, 1, inicio=1)
    store.worker_audit.anchor_file_path.write_text(velha, encoding="utf-8")
    assert store.worker_audit.verify_integrity()[0] is False
    assert store.worker_audit.reconcile_anchor() is True
    assert "defasada" in marcadores(store)[0][0]
    assert store.worker_audit.verify_integrity()[0]


def test_migracao_de_ancora_legada_na_mesma_sequencia(store):
    grava(store, 2)
    store.worker_audit.anchor_file_path.write_text(linha_da_tabela(store), encoding="utf-8")
    assert store.worker_audit.verify_integrity()[0] is False
    assert store.worker_audit.reconcile_anchor() is True
    assert "legada" in marcadores(store)[0][0]
    ok, errs = store.worker_audit.verify_integrity()
    assert ok, errs


def test_reason_e_error_sao_limpos(store):
    r = store.worker_audit.record_event(event_type="sandbox_denied", task_id="t1", run_id="r1",
                                        reason="Timeout: Authorization: Bearer BearerInventado123456",
                                        error="HTTP 401 com sk-or-v1-" + "ab" * 20)
    raw = " ".join(str(x) for x in store.db.execute("SELECT reason, error FROM worker_audit_log WHERE event_id=?", (r.event_id,)).fetchone())
    assert "BearerInventado123456" not in raw
    assert "ab" * 20 not in raw
    assert store.worker_audit.verify_integrity()[0]


def test_valor_apos_flag_de_argv_e_limpo():
    out = sanitize_audit_payload({"cmd": ["w", "--api-token", "tokInventado_123456", "--password=PwInventado99", "--verbose", "x"]})
    assert out["cmd"] == ["w", "--api-token", "[REDACTED]", "--password=[REDACTED]", "--verbose", "x"]


def test_chaves_em_portugues_cookie_e_uri():
    out = sanitize_audit_payload({"senha": "s1Inventada", "passwd": "p1Inventada", "cookie": "c1Inventado",
                                  "db": "postgres://u:UriInventada99@h/d", "nota": "password=NotaInventada"})
    txt = repr(out)
    for seg in ("s1Inventada", "p1Inventada", "c1Inventado", "UriInventada99", "NotaInventada"):
        assert seg not in txt


def test_metricas_numericas_de_tokens_sao_preservadas():
    out = sanitize_audit_payload({"native_output_tokens": 4096, "tokens_in": 12, "token": "tokInventado",
                                  "password": 1234, "flag_token": True})
    assert out["native_output_tokens"] == 4096 and out["tokens_in"] == 12
    assert out["token"] == "[REDACTED]" and out["password"] == "[REDACTED]" and out["flag_token"] == "[REDACTED]"


def test_scrub_texto_sem_segredo_inalterado():
    scrub_audit_text = getattr(_wa, "scrub_audit_text")
    assert scrub_audit_text("worker saiu com codigo 0") == "worker saiu com codigo 0"
    assert scrub_audit_text(None) is None
