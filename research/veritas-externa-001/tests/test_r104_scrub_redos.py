"""P-R104 (VERITAS EXTERNA 001, DUET-104): a limpeza de segredos termina em tempo linear com nomes encadeados
e continua limpando os formatos de antes."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
from ai_coordinator import secret_scrub  # noqa: E402

LIMITE = 5.0


def _tempo_em_subprocesso(expr: str) -> float:
    """Roda a limpeza num processo separado; sem a correcao ela levaria horas, entao o limite derruba o teste."""
    code = ("import sys,time; sys.path.insert(0, sys.argv[1]);\n"
            "from ai_coordinator import secret_scrub, cli, storage\n"
            f"s = {expr}\n"
            "t = time.perf_counter(); secret_scrub.scrub_text(s); cli.scrub(s); storage.scrub(s)\n"
            "print(time.perf_counter() - t)")
    try:
        r = subprocess.run([sys.executable, "-I", "-B", "-c", code, str(SRC)], capture_output=True, text=True,
                           timeout=LIMITE)
    except subprocess.TimeoutExpired:
        raise AssertionError(f"limpeza passou de {LIMITE}s")
    if r.returncode != 0:
        raise AssertionError(r.stderr[-500:])
    return float(r.stdout.strip().splitlines()[-1])


class R104Tempo(unittest.TestCase):
    def test_01_cadeia_com_hifen(self):
        self.assertLess(_tempo_em_subprocesso('"token-" * 3000 + "=("'), LIMITE)

    def test_02_cadeia_com_prefixo(self):
        self.assertLess(_tempo_em_subprocesso('"x_token-" * 3000 + "=("'), LIMITE)

    def test_03_cadeia_entre_aspas(self):
        self.assertLess(_tempo_em_subprocesso('"\\"" + "token_" * 3000 + "\\"=("'), LIMITE)

    def test_04_cadeia_dentro_de_json(self):
        self.assertLess(_tempo_em_subprocesso('__import__("json").dumps({"k": "token-" * 3000 + "=("})'), LIMITE)


class R104Formatos(unittest.TestCase):
    R = secret_scrub.REDACTED

    def test_05_chave_simples(self):
        self.assertNotIn("abc12345", secret_scrub.scrub_text("api_key=abc12345"))

    def test_06_tres_partes_antes(self):
        self.assertNotIn("abcd", secret_scrub.scrub_text("my_service_prod_api_key: 'abcd'"))

    def test_07_oito_partes_antes(self):
        self.assertNotIn("1234", secret_scrub.scrub_text("a_b_c_d_e_f_g_h_token=1234"))

    def test_08_partes_depois(self):
        self.assertNotIn("1234x", secret_scrub.scrub_text("token_id_value=1234x"))

    def test_09_muitas_partes_com_hifen(self):
        self.assertNotIn("12345", secret_scrub.scrub_text("a-b-c-d-e-f-g-h-i-j-k-token=12345"))

    def test_10_json_dentro_de_json(self):
        texto = json.dumps({"ctx": json.dumps({"password": "segredo1"})})
        limpo = secret_scrub.scrub_json_text(texto)
        self.assertNotIn("segredo1", limpo)
        json.loads(limpo)

    def test_11_frase_sem_segredo_fica(self):
        self.assertEqual(secret_scrub.scrub_text("senha: trocar depois"), "senha: trocar depois")

    def test_12_parte_longa_antes(self):
        self.assertNotIn("abcd1234", secret_scrub.scrub_text("servicodepagamentosinterno_api_key=abcd1234"))


if __name__ == "__main__":
    unittest.main()
