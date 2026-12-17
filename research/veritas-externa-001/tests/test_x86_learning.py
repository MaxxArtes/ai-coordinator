"""P-X86: precedentes revisados não somem atrás de experimentos sem revisão; rejeição humana
retira o precedente; o que se grava em observações e revisões passa pela limpeza de segredos.
Todos os segredos aqui são inventados."""
import json
import sqlite3
import unittest

from ai_coordinator.knowledge import KnowledgePrincipal, KnowledgeState, UnifiedKnowledgeCore
from ai_coordinator.knowledge_learning import KnowledgeLearning

P = "proj-x86"
HUMAN = KnowledgePrincipal("dono", "human", {P})
AGENT = KnowledgePrincipal("agente-a", "agent", {P})
ATAC = KnowledgePrincipal("agente-x", "agent", {P})
FORA = KnowledgePrincipal("agente-fora", "agent", {"outro"})
SENHA = "Tr0ub4dor-x86-QwErTy"
TOKEN = "sk-ant-api03-FAKEx86abcdefghijklmnopqrstuvwxyz012345"


class TestX86(unittest.TestCase):
    def setUp(self):
        db = sqlite3.connect(":memory:")
        db.row_factory = sqlite3.Row
        self.db = db
        self.core = UnifiedKnowledgeCore(db)
        self.kl = KnowledgeLearning(self.core)

    def _revisado(self, texto="usar cache redis com timeout curto"):
        e = self.kl.propose_experiment(HUMAN, P, texto, "cai 30%", "nao cai")
        obs = self.kl.record_observation(AGENT, e["id"], outcome="success",
                                         summary="caiu 34%", evidence_refs=["run-1"])
        self.kl.review_observation(HUMAN, e["id"], observation_id=obs,
                                   decision="accepted", reason="conferi")
        return e, obs

    def _ids(self, principal=HUMAN, query="cache redis timeout", **kw):
        return [r["knowledge_id"] for r in self.kl.reviewed_precedents(principal, query=query, **kw)]

    def test_01_cem_experimentos_sem_revisao_nao_escondem(self):
        e, _ = self._revisado()
        for i in range(150):
            self.kl.propose_experiment(ATAC, P, f"cache redis timeout ideia {i}", "x", "y")
        self.assertIn(e["id"], self._ids())

    def test_02_relevancia_maior_nao_esconde(self):
        e, _ = self._revisado("usar cache redis para sessoes")
        for i in range(120):
            self.kl.propose_experiment(ATAC, P, f"cache redis timeout ideia {i}", "x", "y")
        self.assertIn(e["id"], self._ids())

    def test_03_rejeicao_humana_retira_precedente(self):
        e, _ = self._revisado()
        self.core.transition(HUMAN, e["id"], expected_revision=e["revision"],
                             new_state=KnowledgeState.REJECTED, reason="numeros errados")
        self.assertNotIn(e["id"], self._ids())

    def test_04_agente_arquivando_nao_esconde(self):
        e, _ = self._revisado()
        self.core.transition(ATAC, e["id"], expected_revision=e["revision"],
                             new_state=KnowledgeState.ARCHIVED, reason="sumir")
        self.assertIn(e["id"], self._ids())

    def test_05_resumo_da_observacao_sem_segredo(self):
        e = self.kl.propose_experiment(HUMAN, P, "usar cache redis", "a", "b")
        self.kl.record_observation(AGENT, e["id"], outcome="success",
                                   summary=f"rodei com password={SENHA}", evidence_refs=["r"])
        texto = json.dumps(self.kl.timeline(ATAC, e["id"]), ensure_ascii=False)
        cru = " ".join(r[0] for r in self.db.execute("SELECT summary FROM knowledge_experiment_events"))
        self.assertNotIn(SENHA, texto)
        self.assertNotIn(SENHA, cru)

    def test_06_referencias_sem_segredo(self):
        e = self.kl.propose_experiment(HUMAN, P, "usar cache redis", "a", "b")
        self.kl.record_observation(AGENT, e["id"], outcome="success",
                                   summary="rodei", evidence_refs=[f"log {TOKEN}"])
        cru = " ".join(r[0] for r in self.db.execute("SELECT evidence_json FROM knowledge_experiment_events"))
        self.assertNotIn(TOKEN, cru)

    def test_07_motivo_da_revisao_sem_segredo(self):
        e = self.kl.propose_experiment(HUMAN, P, "usar cache redis", "a", "b")
        obs = self.kl.record_observation(AGENT, e["id"], outcome="success", summary="ok", evidence_refs=["r"])
        self.kl.review_observation(HUMAN, e["id"], observation_id=obs, decision="accepted",
                                   reason=f"testei com {TOKEN}")
        cru = " ".join(r[0] for r in self.db.execute("SELECT summary FROM knowledge_experiment_events"))
        self.assertNotIn(TOKEN, cru)

    def test_08_contexto_divergente_continua_fora(self):
        e = self.kl.propose_experiment(HUMAN, P, "usar cache redis", "a", "b", context={"os": "linux"})
        obs = self.kl.record_observation(AGENT, e["id"], outcome="success", summary="ok", evidence_refs=["r"])
        self.kl.review_observation(HUMAN, e["id"], observation_id=obs, decision="accepted", reason="ok")
        self.assertEqual(self._ids(query="cache", context={"os": "windows"}), [])
        res = self.kl.reviewed_precedents(HUMAN, query="cache", context={"arch": "arm"})
        self.assertEqual(res[0]["context_match"], "unconfirmed")

    def test_09_fora_do_projeto_nao_ve(self):
        self._revisado()
        self.assertEqual(self._ids(principal=FORA), [])

    def test_10_sem_revisao_aceita_nada_volta(self):
        e = self.kl.propose_experiment(HUMAN, P, "usar cache redis", "a", "b")
        obs = self.kl.record_observation(AGENT, e["id"], outcome="success", summary="ok", evidence_refs=["r"])
        self.kl.review_observation(HUMAN, e["id"], observation_id=obs, decision="rejected", reason="nao")
        self.assertEqual(self._ids(query="cache"), [])


if __name__ == "__main__":
    unittest.main()
