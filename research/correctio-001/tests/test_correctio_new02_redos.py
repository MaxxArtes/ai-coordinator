"""CORRECTIO NEW-02 regression: an adversarial regex must not stall the broker process.

The search runs in a child process killed after HARD_KILL_S so the unpatched code cannot hang the suite.
Fails on alpha.2 (89f3b4f); passes with patches/new02_tool_broker.patch (+ optional dependency 'regex').
"""
import json, multiprocessing as mp, os, re, tempfile, threading, time, unittest
from types import SimpleNamespace

HARD_KILL_S = 12.0
BOUND_S = 3.0


def _child(q, root, params):
    from ai_coordinator import tool_broker as tb
    gaps, stop = [], threading.Event()
    def beat():
        last = time.perf_counter()
        while not stop.is_set():
            time.sleep(0.005); now = time.perf_counter(); gaps.append(now - last); last = now
    t = threading.Thread(target=beat, daemon=True); t.start()
    ctx = SimpleNamespace(project_root=root, sandbox_root=None, coordinator_private_dir=None)
    t0 = time.perf_counter()
    try:
        r = tb._builtin_workspace_search(ctx, params); err = None
    except Exception as e:  # noqa: BLE001
        r, err = None, f"{type(e).__name__}: {e}"
    stop.set(); t.join(1)
    q.put({"s": time.perf_counter() - t0, "gap": max(gaps) if gaps else 0, "err": err,
           "truncated": r and r["truncated"], "deadline": r and r.get("deadline_exceeded"),
           "matches": r and [(m["path"], m["line"]) for m in r["matches"]]})


def run(root, params):
    ctx = mp.get_context("spawn"); q = ctx.Queue(); p = ctx.Process(target=_child, args=(q, root, params))
    p.start(); p.join(HARD_KILL_S)
    if p.is_alive():
        p.kill(); p.join(); return {"killed": True}
    return q.get()


class TestNew02(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="cx_new02_")
        with open(os.path.join(self.tmp.name, "victim.txt"), "w") as fh:
            fh.write(("a" * 34 + "!\n") * 3)
        with open(os.path.join(self.tmp.name, "code.py"), "w", encoding="utf-8") as fh:
            fh.write("def alpha(x):\n    return x  # TODO\nclass Beta:\n    pass\n# ação straße\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_adversarial_regex_is_bounded_and_process_stays_responsive(self):
        r = run(self.tmp.name, {"pattern": r"(a|a|a)*$", "regex": True})
        self.assertFalse(r.get("killed"), "broker search exceeded the hard kill limit")
        self.assertIsNone(r["err"])
        self.assertLess(r["s"], BOUND_S)
        self.assertLess(r["gap"], 0.5, "search starved other threads of the process")
        self.assertTrue(r["truncated"]) and self.assertTrue(r["deadline"])

    def test_benign_regex_results_match_python_re(self):
        for pat, icase in ((r"def \w+\(", False), (r"TODO|FIXME", False), (r"^class\s+[A-Z]\w*", False), (r"STRASSE|AÇÃO", True)):
            r = run(self.tmp.name, {"pattern": pat, "regex": True, "ignore_case": icase})
            self.assertIsNone(r.get("err")), self.assertFalse(r.get("killed"))
            exp = []
            for name in sorted(os.listdir(self.tmp.name)):
                for n, line in enumerate(open(os.path.join(self.tmp.name, name), encoding="utf-8").read().splitlines(), 1):
                    if re.search(pat, line, re.I if icase else 0):
                        exp.append((name, n))
            self.assertEqual([tuple(m) for m in r["matches"]], exp, pat)

    def test_literal_search_unchanged(self):
        r = run(self.tmp.name, {"pattern": "(a|a|a)*$"})
        self.assertEqual(r["matches"], [])
        self.assertFalse(r["truncated"])


if __name__ == "__main__":
    unittest.main()
