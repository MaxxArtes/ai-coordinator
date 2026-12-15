"""Testes de regressão da pesquisa DISTRIBUTIO 001 (rodar: python3 -I -m unittest discover -s tests -t .. a partir desta pasta)."""
import os, sys, unittest, tempfile, json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import e1_queue_sim as e1
import e2_sched_sim as e2
import e3_envelope as e3


class E1(unittest.TestCase):
    def test_full_protocol_no_loss_no_dup_on_atomic_queues(self):
        for b in ("gh_file", "sqlite", "dist_txn"):
            for s in range(4):
                r = e1.run(b, "full", s)
                self.assertEqual((r["lost"], r["dup_effects"], r["stale_accepted"]), (0, 0, 0), (b, s))

    def test_ablations_break_something(self):
        rs = [e1.run("dist_txn", v, s) for v in ("no_idem",) for s in range(4)]
        self.assertGreater(sum(r["dup_effects"] for r in rs), 0)
        rs = [e1.run("dist_txn", "no_lease", s) for s in range(4)]
        self.assertGreater(sum(r["lost"] for r in rs), 0)


class E2(unittest.TestCase):
    def test_edf_beats_fifo_on_deadlines_without_prediction(self):
        f = sum(e2.run(s, "base", "fifo", "bad")["deadline_miss"] for s in range(4))
        d = sum(e2.run(s, "base", "edf_only", "bad")["deadline_miss"] for s in range(4))
        self.assertLess(d, f)


class E3(unittest.TestCase):
    def test_validator_matches_expectations(self):
        out = e3.evaluate(1)["validator"]["per_kind"]
        for kind, d in out.items():
            self.assertEqual(d["n"], d["as_expected"], kind)

    def test_naive_control_accepts_attacks(self):
        out = e3.evaluate(1)["naive"]["per_kind"]
        self.assertGreater(out["forged_signature"]["accepted"], 0)


if __name__ == "__main__":
    unittest.main()
