"""P-V87: texto comum de falha de tarefa não tira do roteamento um cliente ou provedor inteiro;
erros reais de provedor seguem classificados como antes; Retry-After vindo da saída do worker
não passa de max(espera padrão do tipo, 1 h). Nenhum agente real roda; textos inventados."""
import json
import sqlite3
import unittest

from ai_coordinator import runtime
from ai_coordinator.availability import Health, classify

T0 = 1_000_000.0


def via_worker(stderr="", stdout="", rc=1):
    return runtime.safe_message(stdout, stderr, rc)


class TestV87(unittest.TestCase):
    def setUp(self):
        self.h = Health(sqlite3.connect(":memory:"))

    def falha(self, client, model, stderr="", stdout="", rc=1):
        msg, ra = via_worker(stderr, stdout, rc)
        return self.h.record(client, model, False, msg, at=T0, retry_after=ra)

    def elegivel(self, client, model, dt=1.0):
        return self.h.eligible((client, model), at=T0 + dt)[0]

    def test_contagem_401_nao_e_autenticacao(self):
        r = self.falha("claude", "claude-a", "pytest: 401 passed, 3 failed")
        self.assertNotEqual(classify("claude", "claude-a", "pytest: 401 passed")["kind"], "auth")
        self.assertTrue(r["key"].startswith("model|"))
        self.assertTrue(self.elegivel("claude", "claude-b"))

    def test_numero_que_contem_429_ou_404_nao_e_status(self):
        for texto in ("error: processed 4290 rows before crash",
                      "FAILED tests/test_api.py::test_returns_404",
                      "npm ERR! 404 Not Found - GET registry",
                      "status: 4290 rows queued",
                      "error 40412 in fixture"):
            info = classify("claude", "claude-a", "Worker exit=1: " + texto)
            self.assertNotIn(info["kind"], ("rate_limit", "not_found"), texto)

    def test_status_http_real_continua_reconhecido(self):
        casos = {
            "HTTP 429: Too Many Requests": "rate_limit",
            "HTTP 404: model access not found": "not_found",
            "HTTP 401: Unauthorized": "auth",
            "HTTP status: 403 Forbidden: access denied to model x": "permission",
            "429 Too Many Requests": "rate_limit",
            "error 401 from upstream": "auth",
            "status_code=429": "rate_limit",
        }
        for texto, kind in casos.items():
            self.assertEqual(classify("codex", "gpt-a", texto)["kind"], kind, texto)

    def test_linha_livre_bloqueia_no_maximo_5_min(self):
        for texto in ("AuthenticationError raised in app/auth.py line 88",
                      "build failed: see docs on usage limit of the cache",
                      "fatal: unauthorized: git push to protected branch refused"):
            r = self.falha("claude", "claude-a", texto)
            self.assertLessEqual(r["retry_at"] - T0, 300, texto)
            self.assertTrue(self.elegivel("claude", "claude-b", dt=301), texto)

    def test_cota_por_texto_mantem_o_cliente_fora(self):
        # codex e agy só falam por texto: a cota continua tirando o cliente, por 5 min.
        r = self.falha("codex", "gpt-a", "ERROR: You've hit your usage limit. quota exceeded for account")
        self.assertTrue(r["key"].startswith("client|"))
        self.assertFalse(self.elegivel("codex", "gpt-b"))
        self.assertTrue(self.elegivel("codex", "gpt-b", dt=301))

    def test_chave_invalida_e_autenticacao_do_provedor(self):
        linha = json.dumps({"type": "result", "is_error": True,
                            "result": "Invalid API key \u00b7 Please run /login"})
        r = self.falha("claude", "claude-a", stdout=linha)
        self.assertEqual(r["kind"], "auth")
        self.assertTrue(r["key"].startswith("provider|"))
        self.assertFalse(self.elegivel("claude", "claude-b"))

    def test_erros_estruturados_reais_inalterados(self):
        r = self.falha("claude", "claude-a", stdout=json.dumps(
            {"type": "result", "is_error": True, "result": "Claude AI usage limit reached|1734567890"}))
        self.assertEqual((r["kind"], r["key"].split("|")[0], r["retry_at"] - T0), ("quota", "client", 1800))
        r = self.falha("opencode", "zen/m1", stdout=json.dumps(
            {"error": {"data": {"statusCode": 429, "message": "Rate limit reached"}}}))
        self.assertEqual((r["kind"], r["key"].split("|")[0]), ("rate_limit", "model"))

    def test_retry_after_limitado_a_1h(self):
        linha = json.dumps({"error": {"data": {"statusCode": 429, "message": "usage limit",
                                               "responseHeaders": {"Retry-After": "86400"}}}})
        r = self.falha("claude", "claude-a", stdout=linha)
        self.assertLessEqual(r["retry_at"] - T0, 3600)
        self.assertTrue(self.elegivel("claude", "claude-b", dt=3601))

    def test_retry_after_menor_que_o_padrao_e_respeitado(self):
        linha = json.dumps({"error": {"data": {"statusCode": 429, "message": "Rate limit reached",
                                               "responseHeaders": {"Retry-After": "30"}}}})
        r = self.falha("claude", "claude-a", stdout=linha)
        self.assertEqual(r["retry_at"] - T0, 30)

    def test_sucesso_de_outro_modelo_nao_libera_cota_real(self):
        self.falha("codex", "gpt-a", "quota exceeded for account")
        self.h.record("codex", "gpt-b", True, "", at=T0 + 1)
        self.assertFalse(self.elegivel("codex", "gpt-c", dt=2))


if __name__ == "__main__":
    unittest.main()
