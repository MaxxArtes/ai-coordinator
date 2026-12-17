"""P-U85 (VERITAS EXTERNA 001, DUET-085): uma lista unica de formas de segredo para as quatro limpezas e para a
memoria coletiva. Todos os segredos aqui sao inventados."""
import json
import sqlite3

import pytest

from ai_coordinator import cli, resource_ledger, storage, telemetry
from ai_coordinator.knowledge import KnowledgePrincipal, KnowledgeVisibility, UnifiedKnowledgeCore

try:
    from ai_coordinator import secret_scrub
except ImportError:  # arvore sem P-U85: os testes devem falhar, nao ser pulados
    class secret_scrub:  # noqa: N801
        scrub_text = staticmethod(storage.scrub)

A = "Q7wZ2mK9xR4tV8nB3cY6pL1hJ5gF0dS2aE7uI9oP3kM8vN4b"
CASOS = [
    (f"chave sk-ant-api03-{A[:40]} no log", A[:40]),
    (f"github_pat_{A}{A[:34]}", A[20:]),
    ("AKIAQ7WZ2MK9XR4TV8NB em uso", "Q7WZ2MK9XR4TV8NB"),
    (f"aws_secret_access_key={A[:40]}", A[:40]),
    ("Authorization: Basic dXNlcjpTM2NyM3RQYXNzIQ==", "dXNlcjpTM2NyM3RQYXNzIQ=="),
    ('{"user": "ana", "password": "Tr0ub4dor9x"}', "Tr0ub4dor9x"),
    ('{"password": "correct horse battery 9"}', "horse battery"),
    ("senha: Abc12345x", "Abc12345x"),
    ("postgres://app:S3cretW0rd9@db.local:5432/x", "S3cretW0rd9"),
    ("-----BEGIN PRIVATE KEY-----\nMIIEvQIBADANBgkqhkiG9w0BAQEFAASC" + A + "\n-----END PRIVATE KEY-----", "MIIEvQIBADANBgkq"),
    ("cookie eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dBjftJeZ4CVPmB92K27uhbUJU1p1r_wW1gFWFOEjXk", "dBjftJeZ4CVPmB92"),
    (f"sk_live_{A[:32]}", A[:32]),
    (f"Cookie: session={A[:32]}", A[:32]),
    ("X-Api-Key: QwErTyUiOpAsDfGhJkLzXcVbNm", "QwErTyUiOpAsDfGhJkLzXcVbNm"),
    (f"GOCSPX-{A[:28]}", A[:28]),
    (f"hf_{A[:34]}", A[:34]),
    ("PASSWORD='p@ss w0rd! 9x'", "w0rd! 9x"),
    (f"https://hooks.slack.com/services/T0AAAAAAA/B0BBBBBBB/{A[:24]}", A[:24]),
    (f'{{"x-api-key": "{A[:32]}"}}', A[:32]),
]
FRASES = [
    "token budget: 4000 por tarefa",
    "senha: trocar depois",
    "o ponto-chave e a ordem dos passos",
    "password reset flow implementado em auth.py",
    "commit 3f2a9c1b7e5d4a6f8b0c2e4d6a8b0c2e4d6a8b0c revisado",
    "Bearer of bad news: o teste falhou",
    "token = self.auth.verify(request)",
    "api_key rotation planejada para sexta",
    "cookie: nao usamos aqui",
    "authorization: pendente do gestor",
]

LIMPEZAS = {
    "cli": cli.scrub,
    "storage": storage.scrub,
    "telemetry": telemetry.scrub_sensitive_text,
    "ledger": resource_ledger.scrub_sensitive_text,
}


@pytest.mark.parametrize("nome", sorted(LIMPEZAS))
def test_cada_limpeza_remove_todas_as_formas(nome):
    f = LIMPEZAS[nome]
    vazou = [texto for texto, segredo in CASOS if segredo in f(texto)]
    assert vazou == []


def test_metadados_de_telemetria_e_livro_removem_segredo_em_chave_neutra():
    for texto, segredo in CASOS:
        assert segredo not in json.dumps(telemetry.scrub_sensitive_dict({"nota": texto}))
        assert segredo not in json.dumps(resource_ledger.scrub_sensitive_dict({"nota": texto}))


def test_lista_unica_nao_altera_frases_comuns_nem_e_aplicada_duas_vezes_de_jeito_diferente():
    for frase in FRASES:
        assert secret_scrub.scrub_text(frase) == frase
        assert storage.scrub(frase) == frase
    for texto, _ in CASOS:
        uma = secret_scrub.scrub_text(texto)
        assert secret_scrub.scrub_text(uma) == uma


def test_texto_de_json_dumps_continua_json_valido_sem_o_segredo():
    for texto, segredo in CASOS:
        limpo = storage.scrub(json.dumps({"summary": texto, "pending": [texto]}, ensure_ascii=False))
        json.loads(limpo)
        assert segredo not in limpo


def _core():
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    return UnifiedKnowledgeCore(con)


def test_memoria_coletiva_nao_entrega_segredo_a_outro_agente():
    core = _core()
    a = KnowledgePrincipal("agente-a", "agent", frozenset({"proj"}))
    b = KnowledgePrincipal("agente-b", "agent", frozenset({"proj"}))
    for texto, segredo in CASOS:
        e = core.capture(a, "proj", "observation", "nota de deploy: " + texto,
                         visibility=KnowledgeVisibility.PROJECT_SHARED, context={"nota": texto}, evidence={"log": texto})
        visto = json.dumps(core.get(b, e["id"]), ensure_ascii=False, default=str)
        assert segredo not in visto
    cru = "\n".join(str(tuple(r)) for r in core.db.execute("SELECT content, context_json, evidence_json FROM knowledge_entries"))
    for _, segredo in CASOS:
        assert segredo not in cru


def test_memoria_coletiva_guarda_texto_comum_como_veio():
    core = _core()
    a = KnowledgePrincipal("agente-a", "agent", frozenset({"proj"}))
    for frase in FRASES:
        e = core.capture(a, "proj", "observation", frase, visibility=KnowledgeVisibility.PROJECT_SHARED,
                         context={"nota": frase})
        assert e["content"] == frase
        ctx = e.get("context") or e.get("context_json")
        ctx = json.loads(ctx) if isinstance(ctx, str) else ctx
        assert ctx == {"nota": frase}


def test_chave_privada_sem_fim_tambem_sai():
    texto = "copiei -----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA" + A + A
    assert "MIIEowIBAAKCAQEA" not in secret_scrub.scrub_text(texto)
    assert A not in telemetry.scrub_sensitive_text(texto)
