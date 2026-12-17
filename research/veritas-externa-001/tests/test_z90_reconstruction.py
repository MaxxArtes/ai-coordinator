"""P-Z90: a reconstrução de rota alternativa não solta dependências, não aceita nó novo já concluído nem
aresta entre nós que já existiam, respeita lista de arestas vazia, e o resumo diz o que muda. Na árvore com
P-U34, erro de plano pela CLI sai como JSON curto. Nenhum agente real roda; planos inventados."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ai_coordinator import cli as _cli
from ai_coordinator.dag import DagValidationError, get_ready_nodes
from ai_coordinator.storage import Store

TEM_U34 = hasattr(_cli, "_CLI_HANDLED_ERRORS")
R1 = {"node_id": "r1", "title": "Migrar por outro caminho"}
R2 = {"node_id": "r2", "title": "Conferir migracao"}


class TestZ90(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="z90_")).resolve()
        proj = self.base / "proj"
        proj.mkdir()
        self.s = Store(root=self.base / "coord")
        self.tid = self.s.new(project=str(proj), goal="z90", mirror=False)["id"]

    def plano(self, concluidos=()):
        nodes = [{"node_id": n, "title": n.upper(), "status": ("completed" if n in concluidos else
                                                             ("blocked" if n == "f" else "pending"))}
                 for n in ("a", "f", "b", "c", "d")]
        edges = [{"from_node": x, "to_node": y} for x, y in (("a", "f"), ("f", "b"), ("b", "c"), ("a", "d"), ("d", "c"))]
        self.s.create_plan_revision(self.tid, nodes=nodes, edges=edges, summary="base")

    def preds(self, prop):
        p = {n: set() for n in prop.nodes}
        for e in prop.edges:
            p[e.to_node].add(e.from_node)
        return p

    def propor(self, rep, **kw):
        return self.s.propose_alternative_route(self.tid, 1, "f", rep, reason="falha em f", **kw)

    def test_reconexao_natural_igual(self):
        self.plano()
        prop = self.propor([R1])
        self.assertEqual(self.preds(prop)["b"], {"r1"})
        self.assertEqual(self.preds(prop)["r1"], {"a"})

    def test_reconexao_escolhida_mantem_sucessor_atras_da_rota_nova(self):
        self.plano()
        prop = self.propor([R1], reconnection_node_id="c")
        self.assertEqual(self.preds(prop)["b"], {"r1"})
        self.assertIn("r1", self.preds(prop)["c"])
        self.assertEqual(prop.metadata["reconnection_points"], ["c"])
        self.assertIn("[b]", prop.diff_summary)

    def test_sucessor_nao_fica_pronto_antes_da_rota_nova(self):
        self.plano()
        prop = self.propor([R1], reconnection_node_id="d")
        self.s.resolve_trajectory_proposal(prop.id, "approved")
        rev = self.s.activate_trajectory_proposal(prop.id)
        self.assertEqual(get_ready_nodes(rev.nodes, rev.edges), ["a"])

    def test_previa_mostra_os_nos_religados(self):
        self.plano()
        pv = self.s.preview_alternative_route(self.tid, 1, "f", [R1], reconnection_node_id="c")
        self.assertEqual(pv.rewired_node_ids, ["b", "c"])

    def test_no_novo_concluido_ou_pulado_recusado(self):
        self.plano()
        for st in ("completed", "skipped", "in_progress"):
            with self.assertRaises(DagValidationError):
                self.propor([dict(R1, status=st)])

    def test_aresta_entre_nos_existentes_recusada(self):
        self.plano()
        with self.assertRaises(DagValidationError):
            self.propor([R1, R2], replacement_edges=[{"from_node": "r1", "to_node": "r2"},
                                                     {"from_node": "d", "to_node": "b"}])

    def test_aresta_do_no_novo_para_existente_aparece_no_resumo(self):
        self.plano()
        prop = self.propor([R1, R2], replacement_edges=[{"from_node": "r1", "to_node": "r2"},
                                                        {"from_node": "r1", "to_node": "d"}])
        self.assertIn("r1", self.preds(prop)["d"])
        self.assertIn("r1->d", prop.diff_summary)

    def test_lista_vazia_explicita_fica_em_paralelo(self):
        self.plano()
        prop = self.propor([R1, R2], replacement_edges=[])
        p = self.preds(prop)
        self.assertEqual(p["r1"], {"a"})
        self.assertEqual(p["r2"], {"a"})
        self.assertEqual(p["b"], {"r1", "r2"})

    def test_resumo_do_proponente_nao_esconde_o_automatico(self):
        self.plano()
        prop = self.propor([R1], reconnection_node_id="c", diff_summary="tudo preservado")
        self.assertTrue(prop.diff_summary.startswith("tudo preservado"))
        self.assertIn("Resumo automatico", prop.diff_summary)
        self.assertIn("[b]", prop.diff_summary)

    def test_substituir_no_concluido_avisa(self):
        self.plano(concluidos=("a", "f"))
        pv = self.s.preview_alternative_route(self.tid, 1, "f", [R1])
        self.assertTrue(any("ja estava concluido" in w for w in pv.warnings))

    @unittest.skipUnless(TEM_U34, "arvore sem P-U34")
    def test_cli_erro_de_plano_sai_como_json(self):
        self.plano()
        env = {k: v for k, v in os.environ.items() if not k.startswith("AI_COORDINATOR_")}
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONPATH"] = str(Path(_cli.__file__).resolve().parent.parent)
        r = subprocess.run([sys.executable, "-m", "ai_coordinator", "--root", str(self.s.root), "route-reconstruct",
                            "--task", self.tid, "--failed-node", "zzz", "--replacement-nodes", json.dumps([R1]),
                            "--propose"], capture_output=True, text=True, env=env, timeout=60, cwd=str(self.base))
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stdout + r.stderr)
        self.assertIn("error", json.loads(r.stdout))


if __name__ == "__main__":
    unittest.main()
