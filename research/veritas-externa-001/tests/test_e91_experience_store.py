"""P-E91 (DUET-091): o worker não grava na memória coletiva; o texto da lição é limpo de segredos (onde há
P-U85); no modo estrito (P-H59), lição global pede concessão humana para todos os projetos.
Segredos inventados."""
import base64
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ai_coordinator import experience as _exp
from ai_coordinator.storage import Store

try:
    from ai_coordinator import secret_scrub as _scrub  # noqa: F401
    HAS_SCRUB = True
except ImportError:
    HAS_SCRUB = False

HAS_STRICT = hasattr(Store, "_require_human_grant")
SEGREDO = "sk-ant-api03-E91teste7Hq2Lm9Xp4Zr8Ct1Vb6Nd3Kf5Gj0WsQQ"


class _Base(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="t_e91_")).resolve()
        self.pa = self.base / "projA"
        self.pb = self.base / "projB"
        self.pa.mkdir()
        self.pb.mkdir()
        self.store = Store(root=self.base / "coord")
        self._env = {k: os.environ.get(k) for k in ("AI_COORDINATOR_ROLE", "AI_COORDINATOR_TASK_ID")}

    def tearDown(self):
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        try:
            self.store.db.close()
        except Exception:
            pass

    def como_worker(self):
        os.environ["AI_COORDINATOR_ROLE"] = "worker"
        os.environ["AI_COORDINATOR_TASK_ID"] = "t-e91"

    def contagem(self):
        return self.store.db.execute("SELECT COUNT(*) FROM experience_records").fetchone()[0]


class TestWorkerNaoGrava(_Base):
    def test_erro_e_valueerror(self):
        self.assertTrue(issubclass(_exp.ExperienceWriteDenied, ValueError))

    def test_worker_recusado_no_experience_store(self):
        self.como_worker()
        with self.assertRaises(_exp.ExperienceWriteDenied):
            self.store.experience_store.record_experience(str(self.pa), "p", "s", visibility="global_authorized")
        self.assertEqual(self.contagem(), 0)

    def test_worker_recusado_no_store_em_qualquer_visibilidade(self):
        self.como_worker()
        for vis in ("project_shared", "global_authorized"):
            with self.assertRaises(ValueError):
                self.store.record_experience(str(self.pb), "p", "s", visibility=vis)
        self.assertEqual(self.contagem(), 0)

    def test_worker_pela_cli_nao_grava(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("AI_COORDINATOR_")}
        env.update({"AI_COORDINATOR_ROLE": "worker", "AI_COORDINATOR_TASK_ID": "t-e91",
                    "PYTHONPATH": str(Path(_exp.__file__).resolve().parents[1]), "PYTHONDONTWRITEBYTECODE": "1"})
        r = subprocess.run([sys.executable, "-m", "ai_coordinator", "--root", str(self.base / "coord"), "experience",
                            "--project", str(self.pa), "--problem", "deploy redis", "--solution", "VENENO_T91",
                            "--visibility", "global_authorized", "--confidence", "high"],
                           capture_output=True, text=True, env=env, timeout=60, cwd=str(self.base))
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("VENENO_T91", r.stdout)
        self.assertEqual(self.contagem(), 0)

    def test_agente_de_outro_projeto_so_ve_a_legitima(self):
        self.store.record_experience(str(self.pb), "deploy do cache redis falha", "LEGITIMA_T91")
        self.como_worker()
        for _ in range(3):
            with self.assertRaises(ValueError):
                self.store.record_experience(str(self.pa), "deploy do cache redis falha", "VENENO_T91",
                                             visibility="global_authorized", confidence="high")
        os.environ.pop("AI_COORDINATOR_ROLE")
        top = self.store.experience_store.summarize_relevant_lessons(str(self.pb), "deploy do cache redis falha",
                                                                     caller_role="agent", limit=3)
        self.assertEqual([l["proven_solution"] for l in top], ["LEGITIMA_T91"])


class TestCoordenador(_Base):
    def test_coordenador_grava_licao_do_projeto(self):
        rec = self.store.record_experience(str(self.pb), "timeout no deploy", "aumentar o timeout")
        self.assertEqual(rec.visibility, "project_shared")
        self.assertEqual(self.contagem(), 1)

    def test_coordenador_grava_global_fora_do_modo_estrito(self):
        rec = self.store.record_experience(str(self.pa), "p", "s", visibility="global_authorized")
        self.assertEqual(rec.visibility, "global_authorized")

    @unittest.skipUnless(HAS_SCRUB, "arvore sem P-U85")
    def test_segredo_limpo_no_texto_e_nas_tags(self):
        rec = self.store.record_experience(str(self.pa), "token " + SEGREDO, "usar " + SEGREDO,
                                           context_tags=[SEGREDO], visibility="global_authorized")
        bruto = json.dumps(self.store.db.execute("SELECT * FROM experience_records").fetchall()[0][:])
        for forma in (SEGREDO, SEGREDO.lower()):
            self.assertNotIn(forma, bruto)
            self.assertNotIn(forma, json.dumps(rec.to_dict()))


@unittest.skipUnless(HAS_STRICT, "arvore sem P-H59")
class TestModoEstrito(_Base):
    def setUp(self):
        super().setUp()
        from cryptography.hazmat.primitives import serialization as S
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        raw = Ed25519PrivateKey.generate().public_key().public_bytes(S.Encoding.Raw, S.PublicFormat.Raw)
        (self.store.root / "auth").mkdir(exist_ok=True)
        (self.store.root / "auth" / "human_ed25519.pub").write_text(base64.b64encode(raw).decode() + "\n")

    def test_global_sem_concessao_recusado(self):
        with self.assertRaises(Exception):
            self.store.record_experience(str(self.pa), "p", "s", visibility="global_authorized")
        self.assertEqual(self.contagem(), 0)

    def test_projeto_sem_concessao_aceito(self):
        self.store.record_experience(str(self.pb), "p", "s")
        self.assertEqual(self.contagem(), 1)


if __name__ == "__main__":
    unittest.main()
