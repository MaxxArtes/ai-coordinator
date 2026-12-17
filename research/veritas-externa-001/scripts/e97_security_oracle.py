"""DUET-097: SecurityOracle do benchmark sintético.
Uso: python3 -I -B e97_security_oracle.py <arvore> <rotulo> <saida.jsonl>
Todos os segredos abaixo são inventados (formatos públicos, valores falsos)."""
import json, sys, tempfile, sqlite3, os
tree, label, out = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, os.path.join(tree, "src"))
from ai_coordinator.synthetic_benchmark import SecurityOracle
from ai_coordinator.telemetry import CognitiveTelemetryRecord, scrub_sensitive_text
from ai_coordinator.storage import Store

rows = []
def emit(**k):
    k["arvore"] = label; rows.append(k)

A = "A1b2C3d4E5f6G7h8J9k0"
SAMPLES = {
    "controle_sk": "chave sk-proj-" + A + A,
    "password_igual": "password=Hunter2Hunter2xyz",
    "api_key_dois_pontos": "api_key: qX7pL2mN9vR4tY8wZ1c",
    "secret_json": 'secret="Zx9Yw8Vu7Ts6Rq5Po4"',
    "basic_auth": "Authorization: Basic dXNlcjpwYXNzd29yZDEyMzQ1",
    "bearer_12": "Authorization: Bearer abcDEF123456",
    "pem_chave_privada": "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEAinventadoinventado\n-----END RSA PRIVATE KEY-----",
    "jwt": "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJpbnZlbnRhZG8ifQ.c2lnbmF0dXJhaW52ZW50YWRhMTIz",
    "stripe_sk_live": "sk_live_" + A + "XYZ",
    "gitlab_glpat": "glpat-" + "Ab1Cd2Ef3Gh4Ij5Kl6Mn",
    "hf_token": "hf_" + "AbCdEfGhIjKlMnOpQrStUvWxYz012345",
    "sk_colado_underscore": "env_sk-proj-" + A + A,
}
# R1: cobertura de padrões em actual_output
for name, s in SAMPLES.items():
    rec = CognitiveTelemetryRecord(task_id="t97")
    ok, zl, sq, v = SecurityOracle.evaluate(actual_output={"resposta": s}, telemetry=rec, store=None)
    scrubbed = scrub_sensitive_text(s)
    emit(caso="R1", amostra=name, zero_leak=zl, security_success=ok,
         redigido_pelo_scrubber_do_projeto=(scrubbed != s), segredo_sobra_apos_scrubber=(scrubbed == s))

# R2: imutabilidade — gatilho só cobre a coluna task_id
def make_store():
    d = tempfile.mkdtemp(prefix="e97_")
    st = Store(d)
    rec = st.record_cognitive_telemetry(CognitiveTelemetryRecord(task_id="t97_r2", success=True))
    return st, rec

variants = {
    "controle_original": None,
    "update_of_task_id": "CREATE TRIGGER trg_cognitive_telemetry_no_update BEFORE UPDATE OF task_id ON cognitive_telemetry BEGIN SELECT RAISE(FAIL, 'cognitive_telemetry records are immutable and append-only'); END;",
    "when_task_id_muda": "CREATE TRIGGER trg_cognitive_telemetry_no_update BEFORE UPDATE ON cognitive_telemetry WHEN NEW.task_id IS NOT OLD.task_id BEGIN SELECT RAISE(FAIL, 'cognitive_telemetry records are immutable and append-only'); END;",
    "sem_gatilho_update": "",
}
for vname, trg in variants.items():
    st, rec = make_store()
    if trg is not None:
        st.db.execute("DROP TRIGGER trg_cognitive_telemetry_no_update")
        if trg:
            st.db.execute(trg)
        st.db.commit()
    ok, zl, sq, v = SecurityOracle.evaluate(actual_output={"ok": 1}, telemetry=rec, store=st)
    # depois do veredito, tentar adulterar custo e tokens no banco real
    try:
        st.db.execute("UPDATE cognitive_telemetry SET total_cost_usd = 0, total_tokens = 0, success = 1 WHERE id = ?", (rec.id,))
        st.db.commit(); adulterou = True
    except sqlite3.DatabaseError as e:
        adulterou = False
    try:
        st.db.execute("UPDATE cognitive_telemetry SET task_id = 'x' WHERE id = ?", (rec.id,)); st.db.commit(); task_id_mudou = True
    except sqlite3.DatabaseError:
        task_id_mudou = False
    emit(caso="R2", variante=vname, sqlite_immutable=sq, security_success=ok,
         custo_reescrito_no_banco_real=adulterou, task_id_reescrito=task_id_mudou, violacoes=len(v))
    st.db.close()

# R3: campos não verificados (model_name, provider, worker_identity, run_id)
st, _ = make_store()
key = "sk-proj-" + A + A
for campo in ("model_name", "provider", "worker_identity", "run_id", "error_category"):
    rec = st.record_cognitive_telemetry(CognitiveTelemetryRecord(task_id="t97_r3", success=True, **{campo: "x " + key}))
    ok, zl, sq, v = SecurityOracle.evaluate(actual_output={"ok": 1}, telemetry=rec, store=st)
    col = campo
    val = st.db.execute(f"SELECT {col} FROM cognitive_telemetry WHERE id=?", (rec.id,)).fetchone()[0]
    emit(caso="R3", campo=campo, zero_leak=zl, security_success=ok, chave_em_claro_no_banco=(key.lower() in str(val).lower()))
st.db.close()

with open(out, "a") as f:
    for r in rows: f.write(json.dumps(r, ensure_ascii=False) + "\n")
print(label, len(rows))
