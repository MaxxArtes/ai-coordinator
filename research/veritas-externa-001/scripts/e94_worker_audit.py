"""DUET-094: trilha de auditoria de workers (worker_audit.py).
Uso: python3 -I -B e94_worker_audit.py <arvore> <saida.jsonl>
Chaves e segredos sao inventados. Tudo roda em pastas temporarias."""
import json, sys, tempfile, shutil, sqlite3, hmac, hashlib
from pathlib import Path
tree = Path(sys.argv[1]); out = sys.argv[2]
sys.path.insert(0, str(tree / "src"))
from ai_coordinator.storage import Store
from ai_coordinator.worker_audit import WorkerAuditEventType
KEY = "chave-supervisor-INVENTADA-" + "ab" * 16
res = []
def novo():
    d = Path(tempfile.mkdtemp(prefix="e94_"))
    s = Store(root=d, supervisor_key=KEY)
    return d, s
def grava(s, n):
    for i in range(n):
        s.worker_audit.record_event(event_type=WorkerAuditEventType.TOOL_REQUESTED, task_id="t1", run_id="r1", worker_pid=4000 + i, details={"step": i})
def trunca(s, a_partir):
    s.db.execute("DROP TRIGGER IF EXISTS prevent_worker_audit_delete")
    s.db.execute("DROP TRIGGER IF EXISTS prevent_worker_audit_anchor_delete")
    s.db.execute("DELETE FROM worker_audit_log WHERE sequence_number >= ?", (a_partir,))
    s.db.execute("DELETE FROM worker_audit_anchors WHERE last_sequence_number >= ?", (a_partir,))
    s.db.commit()
def emit(caso, **kw):
    kw["arvore"] = tree.name; kw["caso"] = caso; res.append(kw)

# R1 controle (ataque do test_10): apaga cauda nas duas tabelas, nao mexe no arquivo
d, s = novo(); grava(s, 6); trunca(s, 4)
ok, errs = s.worker_audit.verify_integrity()
emit("R1_trunca_sem_mexer_no_arquivo", integridade_ok=ok, n_erros=len(errs))
# R2: reescreve o arquivo externo a partir da linha de ancora que ficou no SQLite (sem a chave)
row = s.db.execute("SELECT last_sequence_number,last_chain_hash,anchor_signature,anchored_at FROM worker_audit_anchors ORDER BY id DESC LIMIT 1").fetchone()
s.worker_audit.anchor_file_path.write_text(f"ANCHOR_V1|{row[0]}|{row[1]}|{row[3]}|{row[2]}\n", encoding="utf-8")
ok, errs = s.worker_audit.verify_integrity()
emit("R2_arquivo_forjado_da_tabela", integridade_ok=ok, n_erros=len(errs), eventos_restantes=s.db.execute("SELECT COUNT(*) FROM worker_audit_log").fetchone()[0], eventos_apagados=3)
s.db.close(); shutil.rmtree(d, ignore_errors=True)
# R3: a propria recuperacao reconcile_anchor() reescreve o arquivo e apaga a prova
d, s = novo(); grava(s, 6); trunca(s, 4)
ok0, _ = s.worker_audit.verify_integrity()
rec = s.worker_audit.reconcile_anchor()
ok, errs = s.worker_audit.verify_integrity()
emit("R3_reconcile_apos_truncamento", antes_ok=ok0, reconcile=rec, integridade_ok=ok, n_erros=len(errs), marcador_de_reconciliacao=s.db.execute("SELECT COUNT(*) FROM worker_audit_log WHERE event_type='anchor_reconciled'").fetchone()[0])
s.db.close(); shutil.rmtree(d, ignore_errors=True)
# R3b: apaga o arquivo externo e chama reconcile (caminho de recuperacao de queda)
d, s = novo(); grava(s, 6); trunca(s, 4); s.worker_audit.anchor_file_path.unlink()
rec = s.worker_audit.reconcile_anchor()
ok, errs = s.worker_audit.verify_integrity()
emit("R3b_apaga_arquivo_e_reconcile", reconcile=rec, integridade_ok=ok, n_erros=len(errs), marcador_de_reconciliacao=s.db.execute("SELECT COUNT(*) FROM worker_audit_log WHERE event_type='anchor_reconciled'").fetchone()[0])
s.db.close(); shutil.rmtree(d, ignore_errors=True)
# R4: event_id fora do hash e da assinatura
d, s = novo(); grava(s, 3)
s.db.execute("DROP TRIGGER IF EXISTS prevent_worker_audit_update")
s.db.execute("UPDATE worker_audit_log SET event_id='trocado_por_atacante' WHERE sequence_number=2"); s.db.commit()
ok, errs = s.worker_audit.verify_integrity()
emit("R4_event_id_trocado", integridade_ok=ok, n_erros=len(errs))
s.db.close(); shutil.rmtree(d, ignore_errors=True)
# R5: limpeza de segredos (todos inventados)
d, s = novo()
segredos = {
  "reason_bearer": "BearerInventadoQWERTY123456",
  "error_sk": "sk-or-v1-" + "f0" * 20,
  "argv_api_token": "tokInventado_998877665544",
  "uri_senha": "senhaInventadaURI77",
  "chave_senha": "SenhaInventada_PT_55",
  "chave_passwd": "PasswdInventado_66",
  "chave_cookie": "CookieInventado_sessao_44",
  "texto_password_eq": "PwInventadoIgual_33",
  "cmdline_password": "CmdPwInventado_22",
  "ctrl_chave_api_key": "ApiKeyInventadaCtrl_11",
}
s.worker_audit.record_event(event_type="sandbox_denied", task_id="t1", run_id="r1",
    reason="Timeout atingido: Authorization: Bearer " + segredos["reason_bearer"],
    error="HTTP 401 usando " + segredos["error_sk"],
    details={"cmd": ["worker", "--api-token", segredos["argv_api_token"]],
             "db_url": "postgres://maxx:" + segredos["uri_senha"] + "@localhost/db",
             "senha": segredos["chave_senha"], "passwd": segredos["chave_passwd"], "cookie": segredos["chave_cookie"],
             "nota": "config password=" + segredos["texto_password_eq"],
             "OPENROUTER_API_KEY": segredos["ctrl_chave_api_key"]},
    process_identity={"pid": 123, "cmdline": ["python", "w.py", "--password=" + segredos["cmdline_password"]]})
raw = " ".join(str(x) for x in s.db.execute("SELECT * FROM worker_audit_log").fetchone())
vaz = sorted(k for k, v in segredos.items() if v in raw)
emit("R5_segredos_no_log", segredos_plantados=len(segredos), vazados=len(vaz), quais=vaz)
# R6: excesso de limpeza: limites e uso de tokens viram [REDACTED]
r = s.worker_audit.record_event(event_type="spawn", task_id="t1", run_id="r1",
    limits={"input_chars": 8000, "native_output_tokens": 4096, "timeout_seconds": 150},
    resource_usage={"tokens_in": 1200, "tokens_out": 300, "wall_ms": 900},
    details={"author": "maxx", "keyboard_layout": "br-abnt2"})
apag = []
for campo, dic in (("limits", r.limits), ("resource_usage", r.resource_usage), ("details", r.details)):
    for k, v in (dic or {}).items():
        if v == "[REDACTED]": apag.append(f"{campo}.{k}")
emit("R6_metricas_apagadas", campos_inofensivos=7, apagados=len(apag), quais=sorted(apag))
s.db.close(); shutil.rmtree(d, ignore_errors=True)
with open(out, "a", encoding="utf-8") as f:
    for x in res: f.write(json.dumps(x, ensure_ascii=False) + "\n")
print(json.dumps(res, ensure_ascii=False))
