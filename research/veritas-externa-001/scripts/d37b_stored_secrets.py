"""DUET-037b · segredos colados num checkpoint ou num objetivo ficam gravados no banco compartilhado?
Valores FALSOS no formato de 8 tipos de credencial. Grava via api.Coordinator (mesmo caminho do MCP e da CLI) e lê o
banco SQLite direto. Compara também com as funções de limpeza já existentes no pacote (cli.scrub, scrub_sensitive_text).
Uso: PYTHONPATH=<arvore>/src python3 -P d37b_stored_secrets.py OUT.json"""
import json, os, sqlite3, sys, tempfile
os.environ["AI_COORDINATOR_HOME"] = home = tempfile.mkdtemp()
from ai_coordinator.api import Coordinator
from ai_coordinator import cli
from ai_coordinator.resource_ledger import scrub_sensitive_text
FAKE = {  # valores inventados, só no formato
 "openai_sk": "sk-" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4",
 "github_pat": "ghp_" + "Z" * 36,
 "google_api": "AIza" + "Q" * 35,
 "gitlab_pat": "glpat-" + "x" * 20,
 "password_kv": "password=" + "Hunter2Senha!",
 "bearer": "Bearer " + "eyJhbGciOiJIUzI1NiJ9.e30.abc123def456",
 "uri_userpass": "postgres://admin:" + "S3nhaBanco" + "@db.interno:5432/app",
 "aws_akid": "AKIA" + "ABCDEFGHIJKLMNOP",
}
secret_part = {"openai_sk": FAKE["openai_sk"], "github_pat": FAKE["github_pat"], "google_api": FAKE["google_api"], "gitlab_pat": FAKE["gitlab_pat"],
               "password_kv": "Hunter2Senha!", "bearer": "eyJhbGciOiJIUzI1NiJ9.e30.abc123def456", "uri_userpass": "S3nhaBanco", "aws_akid": FAKE["aws_akid"]}
res = {}
with Coordinator() as c:
    proj = tempfile.mkdtemp()
    for k, v in FAKE.items():
        t = c.new_task(proj, f"configurar acesso com {v}")
        c.checkpoint(t["id"], t["revision"], {"summary": f"usei {v} para testar", "decisions": [f"guardar {v}"]})
        row = c.store.db.execute("SELECT goal, snapshot FROM tasks WHERE id=?", (t["id"],)).fetchone()
        s = secret_part[k]
        res[k] = {"goal_stored_raw": s in row[0], "snapshot_stored_raw": s in row[1],
                  "cli_scrub_would_redact": s not in cli.scrub(f"usei {v} para testar"),
                  "ledger_scrub_would_redact": s not in (scrub_sensitive_text(f"usei {v} para testar") or "")}
json.dump(res, open(sys.argv[1], "w"), indent=1)
print("tipo | objetivo gravado cru | checkpoint gravado cru | cli.scrub limparia | scrub do ledger limparia")
for k, r in res.items(): print(k, "|", r["goal_stored_raw"], "|", r["snapshot_stored_raw"], "|", r["cli_scrub_would_redact"], "|", r["ledger_scrub_would_redact"])
