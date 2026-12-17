"""DUET-085 parte B: um segredo colado numa observacao da memoria coletiva chega a outro agente do projeto?

Agente A grava (project_shared) 6 observacoes, cada uma com um segredo inventado no conteudo e no contexto.
Agente B, autorizado no mesmo projeto, le pelo get e pela busca. Mede tambem os bytes crus do banco.
Uso: PYTHONPATH=<arvore>/src python3 e85b_memory_secret.py <rotulo>
"""
import json, os, sqlite3, sys, tempfile
from ai_coordinator.knowledge import UnifiedKnowledgeCore, KnowledgePrincipal, KnowledgeVisibility

LABEL = sys.argv[1]
A = "Q7wZ2mK9xR4tV8nB3cY6pL1hJ5gF0dS2aE7uI9oP3kM8vN4b"
CASES = [
    ("M1_ghp", f"deploy funciona com GITHUB_TOKEN=ghp_{A[:36]}", f"ghp_{A[:36]}"),
    ("M2_sk", f"a chave do modelo e sk-ant-api03-{A[:40]}", A[:40]),
    ("M3_url", "banco: postgres://app:S3cretW0rd9@db.local:5432/x", "S3cretW0rd9"),
    ("M4_json", 'config {"password": "Tr0ub4dor9x"} resolve o erro', "Tr0ub4dor9x"),
    ("M5_pem", "-----BEGIN PRIVATE KEY-----\nMIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcw" + A + "\n-----END PRIVATE KEY-----", "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcw"),
    ("M6_aws", "AKIAQ7WZ2MK9XR4TV8NB com aws_secret_access_key=" + A[:40], A[:40]),
]
d = tempfile.mkdtemp(prefix="vx85_")
db = os.path.join(d, "k.sqlite")
con = sqlite3.connect(db)
con.row_factory = sqlite3.Row
core = UnifiedKnowledgeCore(con)
a = KnowledgePrincipal("agente-a", "agent", frozenset({"proj"}))
b = KnowledgePrincipal("agente-b", "agent", frozenset({"proj"}))
for cid, text, secret in CASES:
    e = core.capture(a, "proj", "observation", "nota de deploy " + cid + ": " + text,
                     visibility=KnowledgeVisibility.PROJECT_SHARED, context={"nota": text})
    got = core.get(b, e["id"])
    found = core.find(b, query="deploy " + cid, project_id="proj", limit=5)
    in_get = secret in json.dumps(got, ensure_ascii=False, default=str)
    in_find = any(secret in json.dumps(r, ensure_ascii=False, default=str) for r in found)
    con.commit()
    raw = b""
    for f in os.listdir(d):
        with open(os.path.join(d, f), "rb") as fh:
            raw += fh.read()
    print(json.dumps({"arvore": LABEL, "caso": cid, "outro_agente_get": in_get, "outro_agente_busca": in_find,
                      "banco_cru": secret.encode() in raw}))
