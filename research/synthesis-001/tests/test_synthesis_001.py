import os, sys, unittest
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(root, "scripts"))
import check_ledger as L


class T(unittest.TestCase):
    def test_ledger_valid(self):
        rows, erros = L.check(os.path.join(root, "data", "evidence_ledger.csv"))
        self.assertEqual(erros, [])
        self.assertGreaterEqual(len(rows), 30)

    def test_nothing_claimed_on_alpha3_windows_macos(self):
        rows, _ = L.check(os.path.join(root, "data", "evidence_ledger.csv"))
        for r in rows:
            if any(p in r["plataforma"] for p in ("alpha.3", "Windows", "macOS")):
                self.assertIn(r["estado"], ("pendente", "parcial"), r["id"])

    def test_every_queue_mission_present(self):
        rows, _ = L.check(os.path.join(root, "data", "evidence_ledger.csv"))
        for n in range(1, 9):
            self.assertTrue(any(f"DUET-00{n}" in r["missao"] for r in rows), n)


if __name__ == "__main__":
    unittest.main()
