"""Rodar com PYTHONPATH=<src da main com os patches I1+I2 aplicados>.
Concorrência física curta: o braço verificado não serve resposta errada; o leitor legado (controle) serve."""
import json, os, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); SCRIPT = os.path.join(HERE, "..", "scripts", "p1_memory_concurrency.py")

def run(arm, seed=7, secs="3"):
    with tempfile.TemporaryDirectory() as t:
        out = os.path.join(t, "o.json")
        subprocess.run([sys.executable, SCRIPT, out, arm, str(seed), secs], check=True, capture_output=True, timeout=120)
        return json.load(open(out))

class MemoryConcurrency(unittest.TestCase):
    def test_verified_reader_serves_no_wrong_answer(self):
        r = run("api_only"); self.assertEqual(r["wrong_served"], 0); self.assertEqual(r["integrity"], "ok"); self.assertGreater(r["denied"], 0)

    def test_kill9_keeps_db_consistent(self):
        r = run("kill9", secs="4"); self.assertEqual(r["wrong_served"], 0); self.assertEqual(r["integrity"], "ok")

    def test_negative_control_legacy_reader_is_caught(self):
        self.assertGreater(run("legacy_reader")["wrong_served"], 0)

if __name__ == "__main__":
    unittest.main()
