"""P-Y89: insights não ficam mais visíveis que as lições privadas que copiam; conectar projetos sem lista
de autorização só leva lições globais; segredos não ficam crus no insight; no modo estrito, o motor de
insights pela CLI com papel humano exige concessão. Nenhum agente real roda; textos e segredos inventados."""
import base64
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ai_coordinator.storage import Store

PRIV = "PRIVADO_Y89 usar a conta pessoal do dono"
SHARED = "COMPARTILHADO_Y89 reiniciar o pool"
GLOBAL = "GLOBAL_Y89 usar o retry padrao"
TEM_SCRUB = importlib.util.find_spec("ai_coordinator.secret_scrub") is not None
TEM_ESTRITO = importlib.util.find_spec("ai_coordinator.human_authority") is not None


class TestY89(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="y89_")).resolve()
        self.pa, self.pb = self.base / "projA", self.base / "projB"
        self.pa.mkdir()
        self.pb.mkdir()
        self.store = Store(root=self.base / "coord")
        self.eng = self.store.insight_engine

    def exp(self, sol, vis, proj=None, cat="solution_pattern", prob="deploy do cache redis falha no pool"):
        return self.store.experience_store.record_experience(
            project_id=str(proj or self.pa), problem_pattern=prob, solution_pattern=sol, category=cat,
            author="human" if vis == "private_human" else "agent", visibility=vis)

    def agente_ve(self, proj, autorizados=None):
        ins = self.eng.list_incubator(project_id=str(proj), caller_role="agent",
                                      caller_authorized_projects=autorizados)
        return json.dumps([i.to_dict() for i in ins], ensure_ascii=False)

    def test_explorar_com_licao_privada_fica_privado(self):
        self.exp(PRIV, "private_human")
        self.exp(SHARED, "project_shared")
        ins = self.eng.explore(project_id=str(self.pa), topic_or_goal="deploy do cache redis", caller_role="human")
        self.assertIn("PRIVADO_Y89", ins.content)
        self.assertEqual(ins.visibility, "private_human")
        self.assertNotIn("PRIVADO_Y89", self.agente_ve(self.pa))

    def test_resume_do_agente_nao_recebe_licao_privada(self):
        self.exp(PRIV, "private_human")
        self.eng.explore(project_id=str(self.pa), topic_or_goal="deploy do cache redis", caller_role="human")
        task = self.store.new(goal="tarefa A", project=str(self.pa))
        self.assertNotIn("PRIVADO_Y89", json.dumps(self.store.resume(task["id"]), ensure_ascii=False, default=str))

    def test_explorar_so_com_licao_compartilhada_continua_compartilhado(self):
        self.exp(SHARED, "project_shared")
        ins = self.eng.explore(project_id=str(self.pa), topic_or_goal="deploy do cache redis", caller_role="human")
        self.assertEqual(ins.visibility, "project_shared")
        self.assertIn("COMPARTILHADO_Y89", self.agente_ve(self.pa))

    def test_reavaliar_com_correcao_privada_fica_privado(self):
        self.exp(PRIV, "private_human", cat="tool_fix", prob="timeout no worker de deploy")
        ins = self.eng.reevaluate(task_id="general", project_id=str(self.pa),
                                  current_issue="timeout no worker de deploy", caller_role="human")
        self.assertEqual(ins.visibility, "private_human")
        self.assertNotIn("PRIVADO_Y89", self.agente_ve(self.pa))

    def test_conectar_humano_com_licao_privada_fica_privado(self):
        self.exp(PRIV, "private_human")
        ins = self.eng.connect(source_project_id=str(self.pa), target_project_id=str(self.pb),
                               topic="deploy do cache redis", caller_role="human")
        self.assertIsNotNone(ins)
        self.assertEqual(ins.visibility, "private_human")
        self.assertNotIn("PRIVADO_Y89", self.agente_ve(self.pb, [str(self.pb)]))

    def test_agente_sem_lista_nao_leva_licao_de_outro_projeto(self):
        self.exp(SHARED, "project_shared")
        for papel in ("agent", "worker"):
            ins = self.eng.connect(source_project_id=str(self.pa), target_project_id=str(self.pb),
                                   topic="deploy do cache redis", caller_role=papel)
            self.assertIsNone(ins, papel)
        self.assertNotIn("COMPARTILHADO_Y89", self.agente_ve(self.pb, [str(self.pb)]))

    def test_agente_sem_lista_leva_licao_global(self):
        self.exp(GLOBAL, "global_authorized")
        ins = self.eng.connect(source_project_id=str(self.pa), target_project_id=str(self.pb),
                               topic="deploy do cache redis", caller_role="agent")
        self.assertIsNotNone(ins)
        self.assertIn("GLOBAL_Y89", self.agente_ve(self.pb, [str(self.pb)]))

    def test_agente_autorizado_nos_dois_continua_conectando(self):
        self.exp(SHARED, "project_shared")
        ins = self.eng.connect(source_project_id=str(self.pa), target_project_id=str(self.pb),
                               topic="deploy do cache redis", caller_role="agent",
                               caller_authorized_projects=[str(self.pa), str(self.pb)])
        self.assertIsNotNone(ins)

    def test_experiencia_sumida_conta_como_privada(self):
        self.assertEqual(self.eng._visibilidade_experiencias_y89(["exp-que-nao-existe"]), ["private_human"])

    @unittest.skipUnless(TEM_SCRUB, "arvore sem a lista unica (P-U85)")
    def test_segredo_no_insight_nao_fica_cru(self):
        jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ5ODktaW52ZW50YWRvIn0.YXNzaW5hdHVyYS1pbnZlbnRhZGEteTg5"
        chave = "sk-ant-api03-Y89inventadoQ7x9Lm2Pz8Rt4Vb6Nc1Kd3Fg5Hj7Wq9EsZZ"
        self.eng.reevaluate(task_id="general", project_id=str(self.pa), current_issue="falha ao chamar a API",
                            observed_error="401 com Authorization: Bearer " + jwt, caller_role="agent")
        self.eng.explore(project_id=str(self.pa), topic_or_goal="trocar a chave " + chave, caller_role="agent")
        cru = " ".join(str(c) for row in self.store.db.execute("SELECT * FROM insights") for c in row)
        self.assertNotIn(jwt[:30], cru)
        self.assertNotIn(chave[:24], cru)

    @unittest.skipUnless(TEM_ESTRITO, "arvore sem modo estrito (P-H59)")
    def test_modo_estrito_cli_explorar_sem_concessao_recusa(self):
        from cryptography.hazmat.primitives import serialization as S
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        self.exp(PRIV, "private_human")
        raw = Ed25519PrivateKey.generate().public_key().public_bytes(S.Encoding.Raw, S.PublicFormat.Raw)
        (self.store.root / "auth").mkdir(exist_ok=True)
        (self.store.root / "auth" / "human_ed25519.pub").write_text(base64.b64encode(raw).decode() + "\n")
        env = {k: v for k, v in os.environ.items() if not k.startswith("AI_COORDINATOR_")}
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        r = subprocess.run([sys.executable, "-m", "ai_coordinator", "--root", str(self.store.root), "insight",
                            "--project", str(self.pa), "--explore", "deploy do cache redis"],
                           capture_output=True, text=True, env=env, timeout=60, cwd=str(self.base))
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("PRIVADO_Y89", r.stdout)


if __name__ == "__main__":
    unittest.main()
