import sys, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "proto")); sys.path.insert(0, str(HERE / "scripts"))
import auth as A
import e1_corpus as E


class T(unittest.TestCase):
    def test_corpus_all_expected(self):
        bad = [r for r in E.run() if not r["ok"]]
        self.assertEqual(bad, [])

    def test_every_check_but_well_formed_is_necessary(self):
        for chk in A.CHECKS:
            if chk == "well_formed":
                continue
            rows = E.run(disabled={chk})
            self.assertTrue(any(r["group"] == "attack" and r["got"] == "allow" for r in rows), chk)

    def test_self_issuance_by_process_name(self):
        for chain in (["claude"], ["Claude.exe", "pwsh"], ["node", "codex"], ["opencode"]):
            self.assertEqual(E.world().decide(E.open_req(opener_chain=chain))[0], "deny", chain)

    def test_shell_reads_never_claimed_covered(self):
        for mode in ("cooperative", "mediated", "mediated_search"):
            self.assertEqual(E.world().decide(E.native("Bash", mode))[0], "uncovered")

    def test_fail_closed_on_garbage(self):
        p = E.world()
        for g in (None, 1, "x", [], {"op": "read"}, {"op": "send", "sid": 3}, {"op": "open"}):
            self.assertEqual(p.decide(g)[0], "deny", g)

    def test_alpha2_like_control_lets_self_issuance_through(self):
        self.assertEqual(E.world(A.Alpha2Like).decide(E.open_req(opener_chain=["claude"]))[0], "allow")

    def test_approval_single_use_and_bound(self):
        p = E.world(); sid = E.setup(p)
        a = p.issue_approval(sid, "pr-comment", "resumo", 15.0, True)
        self.assertEqual(p.decide(E.send(sid, a, payload="x"))[0], "deny")
        self.assertEqual(p.decide(E.send(sid, a))[0], "allow")
        self.assertEqual(p.decide(E.send(sid, a))[0], "deny")


if __name__ == "__main__":
    unittest.main()
