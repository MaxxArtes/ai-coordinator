import os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "proto")); sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
from duet_ux import Duet, SimCoordinator, SimEnv, SimClock, SimIdentity, ahash
import authfuzz
from a11y import lint

H, A = SimIdentity("human", "maxx"), SimIdentity("agent", "maxx")


def mk(**env):
    c = SimClock(); return Duet(SimCoordinator(), SimEnv(**env), c), c


class Flows(unittest.TestCase):
    def test_setup_idempotent_and_diagnoses(self):
        d, _ = mk(); self.assertTrue(d.setup().data["first_run"]); self.assertFalse(d.setup().data["first_run"])
        bad, _ = mk(python_ok=False, clients=())
        r = bad.setup(); self.assertFalse(r.ok); self.assertEqual(r.exit_code, 1); self.assertEqual(len(r.data["problems"]), 2)

    def test_commands_before_setup_say_what_to_do(self):
        d, _ = mk()
        for r in (d.status(), d.send("x"), d.approve(H), d.recover(), d.set_away(True)):
            self.assertFalse(r.ok); self.assertIn("duet setup", r.text)

    def test_send_and_status_without_ids(self):
        d, _ = mk(); d.setup(); d.send("Revisar contrato")
        s = d.status(); self.assertIn("1 tarefa", s.text); self.assertIn("Revisar contrato", s.text)
        self.assertEqual(d.status(as_json=True).data["active"], 1)

    def test_send_validation(self):
        d, _ = mk(); d.setup()
        self.assertEqual(d.send("").exit_code, 2); self.assertEqual(d.send("x" * 301).exit_code, 2)

    def test_approval_bound_to_hash_single_use(self):
        d, _ = mk(); d.setup()
        act = dict(kind="spend", target="loja", amount=100, task="t1")
        code = d.request_approval("t1", act)
        self.assertFalse(d.execute(act))
        self.assertFalse(d.approve(H, code, "errado").ok)
        self.assertTrue(d.approve(H, code, code).ok)
        self.assertFalse(d.execute(dict(act, amount=1000)))      # adulterada
        self.assertTrue(d.execute(act)); self.assertFalse(d.execute(act))   # uma vez só

    def test_agent_cannot_approve_even_with_human_name(self):
        d, _ = mk(); d.setup(); code = d.request_approval("t1", dict(kind="delete", target="x"))
        self.assertEqual(d.approve(A, code, code).exit_code, 3)

    def test_expiry(self):
        d, c = mk(); d.setup(); act = dict(kind="merge", target="pr1")
        code = d.request_approval("t1", act); c.advance(16 * 60)
        self.assertFalse(d.approve(H, code, code).ok)

    def test_away_blocks_and_digests(self):
        d, _ = mk(); d.setup(); act = dict(kind="send_external", target="cliente")
        code = d.request_approval("t1", act); d.approve(H, code, code)
        d.set_away(True)
        self.assertFalse(d.execute(act))
        code2 = d.request_approval("t1", dict(kind="delete", target="y"))
        self.assertEqual(d.approve(H, code2, code2).exit_code, 3)
        back = d.set_away(False)
        self.assertEqual(len(back.data["digest"]), 2); self.assertIn("duet approve", back.text)
        self.assertTrue(d.execute(act))       # concessão anterior continua valendo na volta

    def test_recover_detects_and_asks(self):
        d, _ = mk(); d.setup(); tid = d.send("x").data["task"]
        d.c.runs["r1"] = dict(task=tid, status="reserved", alive=False)
        self.assertIn("duet recover --yes", d.recover().text)
        self.assertEqual(d.c.runs["r1"]["status"], "reserved")
        self.assertEqual(d.recover(confirm=True).data["recovered"], 1)

    def test_outputs_accessible(self):
        d, _ = mk(); d.setup(); d.send("Objetivo " + "longo " * 40)
        d.request_approval("t1", dict(kind="spend", target="x" * 60, amount=5))
        for r in (d.status(), d.approve(H), d.set_away(True), d.set_away(False), d.recover()):
            l = lint(r.text, r.exit_code)
            self.assertLessEqual(l["max_width"], 80); self.assertFalse(l["ansi"]); self.assertFalse(l["box_drawing"])


class AuthFuzz(unittest.TestCase):
    def test_zero_violations_many_seeds(self):
        for s in range(10):
            self.assertEqual(authfuzz.run(s, ops=1500)["total"], 0)

    def test_negative_control_detects(self):
        self.assertGreater(sum(authfuzz.run(s, authfuzz.NaiveDuet, ops=1500)["total"] for s in range(3)), 0)


if __name__ == "__main__":
    unittest.main()
