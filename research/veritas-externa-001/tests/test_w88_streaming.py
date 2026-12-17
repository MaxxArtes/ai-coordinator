"""P-W88: a limpeza do fluxo de saída dos workers tira os segredos do log em disco mesmo quando o
segredo chega partido entre blocos; a resposta do worker é extraída da saída crua em memória, sem
ser alterada nem cortada; acima do limite de captura a tarefa falha com aviso, sem aceitar resposta
cortada. Nenhum agente real roda; todos os segredos são inventados."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ai_coordinator.cli import response_text, run_worker
from ai_coordinator.storage import Store
from ai_coordinator.streaming import SafeStreamConsumer

ECHO = [sys.executable, "-I", "-c", "import sys; sys.stdout.write(sys.stdin.read()); sys.stdout.flush()"]

# Segredos inventados, de formatos diferentes.
SEGREDOS = [
    "sk-ant-api03-" + "Q7x9Lm2Pz8Rt4Vb6Nc1Kd3Fg5Hj7Wq9Es" * 2,
    "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8",
    "AKIA" + "Z7Q4W2E8R6T1Y3U5",
    "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ1c3VhcmlvLWZpY3RpY2lvIn0.c2lnbmF0dXJhLWZpY3RpY2lhLWU4OA",
    "xoxb-" + "1234567890-0987654321-AbCdEfGhIjKlMnOpQrStUvWx",
]
LINHAS = [
    "export ANTHROPIC_API_KEY=" + SEGREDOS[0],
    "git remote set-url origin https://x-access-token:" + SEGREDOS[1] + "@github.com/org/repo.git",
    "aws_access_key_id = " + SEGREDOS[2],
    "Authorization: Bearer " + SEGREDOS[3],
    "SLACK_TOKEN=" + SEGREDOS[4],
]
PEM_CORPO = "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7FicticiaChaveE88"
PEM = "-----BEGIN PRIVATE KEY-----\n" + (PEM_CORPO + "\n") * 6 + "-----END PRIVATE KEY-----\n"


def rodar(texto, chunk=4096, max_capture=None):
    tmp = tempfile.mkdtemp(prefix="w88_")
    c = SafeStreamConsumer(stdout_path=os.path.join(tmp, "out.log"), stderr_path=os.path.join(tmp, "err.log"),
                           chunk_size=chunk)
    if max_capture is not None:
        c.max_capture_chars = max_capture
    p = subprocess.Popen(ECHO, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, encoding="utf-8")
    r = c.consume(p, timeout_seconds=60, stdin_data=texto)
    disco = Path(tmp, "out.log").read_text(encoding="utf-8")
    return r, disco


class TestW88(unittest.TestCase):
    def test_segredos_partidos_em_blocos_pequenos_saem_do_log(self):
        texto = "\n".join(LINHAS) + "\n"
        for chunk in (7, 4096):
            r, disco = rodar(texto, chunk=chunk)
            for s in SEGREDOS:
                for pedaco in (s, s[:20], s[-20:]):
                    self.assertNotIn(pedaco, disco, (chunk, pedaco))
                    self.assertNotIn(pedaco, r.stdout, (chunk, pedaco))

    def test_chave_privada_partida_nao_vaza(self):
        r, disco = rodar("antes\n" + PEM + "depois\n", chunk=7)
        self.assertNotIn(PEM_CORPO[:24], disco)
        self.assertIn("antes", disco)
        self.assertIn("depois", disco)

    def test_marcador_redacted_continua(self):
        r, disco = rodar('password="minha senha inventada 88"\n', chunk=7)
        self.assertNotIn("inventada 88", disco)
        self.assertIn("[REDACTED]", disco)

    def test_linha_comum_preservada_no_log(self):
        linha = "x = 1\nfor i in range(10):\n    x += i\n"
        r, disco = rodar(linha, chunk=7)
        self.assertEqual(disco, linha)

    def test_resposta_com_codigo_igual_pela_saida_crua(self):
        corpo = 'token = self.auth.verify(request)\napi_key = os.environ["API_KEY"]\nreturn token\n'
        r, _ = rodar(corpo, chunk=7)
        self.assertEqual(r.raw_stdout, corpo)
        self.assertEqual(response_text("agy", r.raw_stdout, None).strip(), corpo.strip())

    def test_json_do_claude_continua_valido(self):
        for corpo in ('api_key = os.environ["API_KEY"]\n', 'pw = "password=hunter22\\"x"\nprint(pw)\n'):
            texto = json.dumps({"result": corpo, "usage": {"total_tokens": 3}})
            r, _ = rodar(texto, chunk=7)
            self.assertEqual(response_text("claude", r.raw_stdout, None).strip(), corpo.strip())

    def test_resposta_de_200k_volta_inteira(self):
        corpo = ("linha de resposta util 0123456789\n" * 6000)[:200_000]
        r, _ = rodar(json.dumps({"result": corpo}))
        self.assertFalse(r.raw_truncated)
        self.assertEqual(response_text("claude", r.raw_stdout, None), corpo)

    def test_acima_do_limite_marca_corte(self):
        r, _ = rodar("a" * 5000 + "\n", max_capture=1000)
        self.assertTrue(r.raw_truncated)
        self.assertLessEqual(len(r.raw_stdout), 1000)

    def test_linha_gigante_sem_quebra_nao_vaza_nem_trava(self):
        texto = "palavra " * 20_000 + "Authorization: Bearer " + SEGREDOS[3]
        r, disco = rodar(texto, chunk=4096)
        self.assertNotIn(SEGREDOS[3][:20], disco)
        self.assertIn("palavra", disco)
        self.assertEqual(r.raw_stdout, texto)

    def test_linha_gigante_nao_corta_no_meio_da_chave(self):
        # o primeiro corte cai perto do caractere 65.536; a chave é posta em volta dele
        for n in range(8180, 8192):
            texto = "palavra " * n + 'password = "minha senha inventada com espacos"' + "y" * 5000
            r, disco = rodar(texto, chunk=4096)
            self.assertNotIn("senha inventada", disco, n)
            self.assertNotIn("com espacos", disco, n)

    def test_cli_conclui_resposta_com_codigo_que_o_log_alteraria(self):
        res = worker_falso(json.dumps({"result": 'api_key = os.environ["API_KEY"]\n'}))
        self.assertEqual(res.get("status"), "complete")

    def test_cli_falha_com_aviso_quando_a_resposta_passa_do_limite(self):
        antigo = SafeStreamConsumer.max_capture_chars
        SafeStreamConsumer.max_capture_chars = 1000
        try:
            res = worker_falso(json.dumps({"result": "x" * 4000}))
        finally:
            SafeStreamConsumer.max_capture_chars = antigo
        self.assertNotEqual(res.get("status"), "complete")
        erros = " ".join(str(a.get("error")) for a in res.get("attempts", []))
        self.assertIn("limite de captura", erros)


def worker_falso(saida):
    base = Path(tempfile.mkdtemp(prefix="w88cli_")).resolve()
    (base / "project").mkdir()
    store = Store(root=base / "coord")
    task = store.new(goal="W88 cli", project=str(base / "project"))
    ans = base / "ans.json"
    ans.write_text(saida, encoding="utf-8")
    worker = base / "worker.py"
    worker.write_text("import sys\nsys.stdin.read()\nsys.stdout.write(open(%r).read())\n" % str(ans),
                      encoding="utf-8")
    inp = base / "in.md"
    inp.write_text("Pergunta curta.", encoding="utf-8")
    cfg = {
        "limits": {"input_chars": 5000, "output_chars": 5000, "worker_calls_per_task": 5,
                   "attempts_per_run": 1, "timeout_seconds": 30, "max_memory_bytes": 512 * 1024 * 1024,
                   "max_processes": 8},
        "security": {},
        "availability": {"enabled": False},
        "routes": {"general": {"candidates": [{"client": "openrouter", "model": "m-w88", "plain_prompt": True}]}},
        "launchers": {"openrouter": [sys.executable, str(worker)]},
    }
    return run_worker(store=store, config=cfg, ident=task["id"], category="general", input_file=str(inp))


if __name__ == "__main__":
    unittest.main()
