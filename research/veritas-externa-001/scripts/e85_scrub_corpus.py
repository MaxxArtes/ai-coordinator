"""DUET-085: cobertura das limpezas de segredos do AI Coordinator.

Roda dentro de uma arvore (PYTHONPATH=<arvore>/src). Para cada item do corpus e cada limpeza existente
(cli.scrub, storage.scrub, telemetry.scrub_sensitive_text, telemetry.scrub_sensitive_dict, resource_ledger.scrub_sensitive_text,
resource_ledger.scrub_sensitive_dict e a memoria coletiva, que nao limpa) diz se o segredo saiu, saiu pela metade ou ficou.
Todos os segredos sao inventados. Saida: uma linha JSON por (limpeza, item) em stdout.
"""
import json, sys, importlib

LABEL = sys.argv[1]
A = "Q7wZ2mK9xR4tV8nB3cY6pL1hJ5gF0dS2aE7uI9oP3kM8vN4b"  # 48 letras aleatorias inventadas

SECRETS = [
    # (id, texto, segredo que precisa sumir)
    ("S01_sk", f"chave sk-ant-api03-{A[:40]} no log", f"sk-ant-api03-{A[:40]}"),
    ("S02_ghp", f"token ghp_{A[:36]} usado", f"ghp_{A[:36]}"),
    ("S03_github_pat", f"github_pat_{A}{A[:34]}", f"github_pat_{A}{A[:34]}"[11:]),
    ("S04_glpat", f"glpat-{A[:20]}", A[:20]),
    ("S05_akia", "AKIAQ7WZ2MK9XR4TV8NB em uso", "AKIAQ7WZ2MK9XR4TV8NB"),
    ("S06_aws_secret_env", f"aws_secret_access_key={A[:40]}", A[:40]),
    ("S07_aiza", f"AIza{A[:35]}", f"AIza{A[:35]}"[4:]),
    ("S08_slack", f"xoxb-123456789012-{A[:24]}", A[:24]),
    ("S09_bearer", f"Authorization: Bearer {A[:32]}", A[:32]),
    ("S10_basic", "Authorization: Basic dXNlcjpTM2NyM3RQYXNzIQ==", "dXNlcjpTM2NyM3RQYXNzIQ=="),
    ("S11_env_pw", "DB_PASSWORD=Tr0ub4dor9x", "Tr0ub4dor9x"),
    ("S12_json_pw", '{"user": "ana", "password": "Tr0ub4dor9x"}', "Tr0ub4dor9x"),
    ("S13_json_pw_space", '{"password": "correct horse battery 9"}', "correct horse battery 9"),
    ("S14_yaml_pw", "db:\n  password: Tr0ub4dor9x\n", "Tr0ub4dor9x"),
    ("S15_senha", "senha: Abc12345x", "Abc12345x"),
    ("S16_url", "postgres://app:S3cretW0rd9@db.local:5432/x", "S3cretW0rd9"),
    ("S17_pem", "-----BEGIN PRIVATE KEY-----\nMIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7" + A + "\n-----END PRIVATE KEY-----", "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7"),
    ("S18_jwt", "cookie eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dBjftJeZ4CVPmB92K27uhbUJU1p1r_wW1gFWFOEjXk", "dBjftJeZ4CVPmB92K27uhbUJU1p1r_wW1gFWFOEjXk"),
    ("S19_stripe", f"sk_live_{A[:32]}", A[:32]),
    ("S20_openrouter", f"OPENROUTER_API_KEY=sk-or-v1-{A[:40]}", A[:40]),
    ("S21_gh_token_hdr", f"Authorization: token gho_{A[:36]}", A[:36]),
    ("S22_cookie", f"Cookie: session={A[:32]}", A[:32]),
    ("S23_client_secret", f"client_secret={A[:30]}", A[:30]),
    ("S24_gocspx", f"GOCSPX-{A[:28]}", A[:28]),
    ("S25_npm", f"//registry.npmjs.org/:_authToken=npm_{A[:36]}", A[:36]),
    ("S26_hf", f"hf_{A[:34]}", A[:34]),
    ("S27_json_private_key", '{"private_key": "-----BEGIN PRIVATE KEY-----\\nMIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7\\n-----END PRIVATE KEY-----\\n"}', "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7"),
    ("S28_quoted_spaces", "PASSWORD='p@ss w0rd! 9x'", "p@ss w0rd! 9x"),
    ("S29_slack_webhook", f"https://hooks.slack.com/services/T0AAAAAAA/B0BBBBBBB/{A[:24]}", A[:24]),
    ("S30_api_key_json", f'{{"x-api-key": "{A[:32]}"}}', A[:32]),
]

BENIGN = [
    ("B01", "token budget: 4000 por tarefa"),
    ("B02", "senha: trocar depois"),
    ("B03", "o ponto-chave e a ordem dos passos"),
    ("B04", "password reset flow implementado em auth.py"),
    ("B05", "commit 3f2a9c1b7e5d4a6f8b0c2e4d6a8b0c2e4d6a8b0c revisado"),
    ("B06", "id 9b2e7c1a-4f3d-4e8a-9c1b-2d3e4f5a6b7c"),
    ("B07", "Bearer of bad news: o teste falhou"),
    ("B08", "token = self.auth.verify(request)"),
    ("B09", "secret_santa_list.md atualizado"),
    ("B10", "api_key rotation planejada para sexta"),
]


def classify(out, secret):
    if not isinstance(out, str):
        out = json.dumps(out, ensure_ascii=False)
    if secret in out:
        return "vazou"
    w = 8
    for i in range(0, max(1, len(secret) - w + 1)):
        piece = secret[i:i + w]
        if len(piece) == w and piece.strip() and piece in out and not piece.isspace():
            return "parcial"
    return "removido"


def get(mod, name):
    try:
        m = importlib.import_module("ai_coordinator." + mod)
        return getattr(m, name, None)
    except Exception as exc:  # pragma: no cover
        return None

funcs = {
    "cli.scrub": get("cli", "scrub"),
    "storage.scrub": get("storage", "scrub"),
    "telemetry.text": get("telemetry", "scrub_sensitive_text"),
    "ledger.text": get("resource_ledger", "scrub_sensitive_text"),
}
tdict = get("telemetry", "scrub_sensitive_dict")
ldict = get("resource_ledger", "scrub_sensitive_dict")

for name, f in funcs.items():
    if f is None:
        continue
    for sid, text, secret in SECRETS:
        out = f(text)
        print(json.dumps({"arvore": LABEL, "limpeza": name, "item": sid, "resultado": classify(out, secret)}))
    for bid, text in BENIGN:
        out = f(text)
        print(json.dumps({"arvore": LABEL, "limpeza": name, "item": bid, "resultado": "intacto" if out == text else "alterado", "saida": out}, ensure_ascii=False))

# Metadados (dict): o segredo como valor de uma chave neutra ("nota") e o texto inteiro.
for name, f in (("telemetry.dict", tdict), ("ledger.dict", ldict)):
    if f is None:
        continue
    for sid, text, secret in SECRETS:
        out = f({"nota": text})
        print(json.dumps({"arvore": LABEL, "limpeza": name, "item": sid, "resultado": classify(out, secret)}))
    for bid, text in BENIGN:
        out = f({"nota": text})
        print(json.dumps({"arvore": LABEL, "limpeza": name, "item": bid, "resultado": "intacto" if out == {"nota": text} else "alterado"}, ensure_ascii=False))
