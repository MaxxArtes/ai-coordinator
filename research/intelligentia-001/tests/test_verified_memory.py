"""Testes do prototipo de memoria verificada (stdlib unittest).
Rodar: python3 -m unittest discover -s research/intelligentia-001/tests -v
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "prototypes"))
from verified_memory import VerifiedMemory  # noqa: E402


class VerifiedMemoryTests(unittest.TestCase):
    def setUp(self):
        self.m = VerifiedMemory()

    def test_hipotese_nao_e_servida(self):
        self.m.claim("P1", "sig", "f", "f(a)", "a1", "t1", "sha1")
        self.assertIsNone(self.m.get({"P1"}, "P1", "sig", "f", "sha1"))

    def test_oraculo_promove_e_sha_invalida(self):
        cid = self.m.claim("P1", "sig", "f", "f(a)", "a1", "t1", "sha1")
        self.assertTrue(self.m.verify(cid, "f(a)", "sha1"))
        self.assertEqual(self.m.get({"P1"}, "P1", "sig", "f", "sha1"), "f(a)")
        self.assertIsNone(self.m.get({"P1"}, "P1", "sig", "f", "sha2"))  # fonte mudou
        self.assertIsNone(self.m.get({"P1"}, "P1", "sig", "f", "sha1"))  # ficou invalidado

    def test_rejeicao_vira_memoria_de_erro(self):
        cid = self.m.claim("P1", "sig", "f", "POISON", "a4", "t1", "sha1")
        self.assertFalse(self.m.verify(cid, "f(a)", "sha1"))
        self.assertTrue(self.m.rejected_before("P1", "sig", "f", "POISON"))

    def test_quorum_conta_principais_nao_afirmacoes(self):
        for i in range(5):
            self.m.claim("P1", "const", "X", "1", "a4", f"t{i}", "sha1")
        self.assertIsNone(self.m.try_quorum("P1", "const", "X", "sha1"))
        self.m.claim("P1", "const", "X", "1", "a1", "t9", "sha1")
        self.assertEqual(self.m.try_quorum("P1", "const", "X", "sha1"), "1")

    def test_contradicao_bloqueia_quorum(self):
        self.m.claim("P1", "const", "X", "1", "a1", "t1", "sha1")
        self.m.claim("P1", "const", "X", "2", "a2", "t2", "sha1")
        self.m.claim("P1", "const", "X", "1", "a3", "t3", "sha1")
        self.assertEqual(self.m.try_quorum("P1", "const", "X", "sha1"), "contradiction")
        self.assertIsNone(self.m.get({"P1"}, "P1", "const", "X", "sha1"))

    def test_acl_antes_da_consulta(self):
        cid = self.m.claim("P1", "sig", "f", "f(a)", "a1", "t1", "sha1")
        self.m.verify(cid, "f(a)", "sha1")
        self.assertEqual(self.m.get({"P2"}, "P1", "sig", "f", "sha1"), "DENIED")

    def test_reinicio_preserva_verificado(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "m.db")
        m = VerifiedMemory(p)
        cid = m.claim("P1", "sig", "f", "f(a)", "a1", "t1", "sha1")
        m.verify(cid, "f(a)", "sha1")
        m.close()
        m2 = VerifiedMemory(p)
        self.assertEqual(m2.get({"P1"}, "P1", "sig", "f", "sha1"), "f(a)")
        m2.close()


if __name__ == "__main__":
    unittest.main()
