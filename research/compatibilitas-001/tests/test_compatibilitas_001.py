import copy, os, random, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "proto"))
import compat as C

ALL = {"drop": 0.05, "dup": 0.15, "reorder": 0.1, "crash": 0.05, "ignore_cancel": 0.3, "garbled_result": 0.05}


def fuzz(co, n=600, seed=7, agents=(("claude_code", "2.1.322"),), faults=ALL):
    r = random.Random(seed)
    for i in range(n):
        agent, ver = r.choice(agents)
        ad = C.FakeAdapter(agent, ver, set(C.CAPS), seed * 100000 + i, faults)
        co.execute(ad, f"t{i}", r.randint(1, 5) if r.random() < 0.3 else None)
    return C.oracle(co)


class Homologated:
    """Hypothetical: pretend cancel/structured_result/state_query were confirmed for Claude Code 2.1.322."""
    def __enter__(self):
        self.saved = copy.deepcopy(C.MATRIX)
        for c in ("cancel", "structured_result", "state_query"):
            C.MATRIX["claude_code"][c] = (C.CONFIRMED, "HIPOTÉTICO")
    def __exit__(self, *a):
        C.MATRIX.clear(); C.MATRIX.update(self.saved)


class T(unittest.TestCase):
    def test_version_gating(self):
        self.assertTrue(C.allowed("claude_code", "dispatch", "2.1.322"))
        self.assertTrue(C.allowed("claude_code", "dispatch", "v2.1.322"))
        for v in ("2.1.399", "2.x", "", None):
            self.assertFalse(C.allowed("claude_code", "dispatch", v), v)
        self.assertFalse(C.allowed("unknown_agent", "dispatch", "1.0.0"))
        self.assertEqual(C.effective_level("claude_code", "mcp_stdio", "2.1.322", quarantined={"mcp_stdio"}), C.UNKNOWN)

    def test_plan_from_repo_evidence(self):
        p = C.plan("claude_code", "2.1.322")
        self.assertEqual(p, {"dispatch": True, "reads": "mediated", "cancel": "fence_kill_reconcile",
                             "output": "final_only", "result": "human_review", "reconcile": "uncertain_to_review"})
        for a, v in (("codex", "0.175.0"), ("opencode", "2.5.1"), ("agy", "1.5.16")):
            self.assertFalse(C.plan(a, v)["dispatch"], a)

    def test_declared_capabilities_ignored(self):
        co = C.Coordinator()
        co.execute(C.FakeAdapter("codex", "0.175.0", set(C.CAPS), 1, {}), "x")
        self.assertEqual(co.state["x"], "refused")
        tr = C.Coordinator(trusting=True)
        tr.execute(C.FakeAdapter("codex", "0.175.0", set(C.CAPS), 1, {}), "x")
        self.assertNotEqual(tr.state["x"], "refused")

    def test_fence_blocks_effects_after_cancel(self):
        f = dict(ALL, ignore_cancel=1.0)
        self.assertEqual(fuzz(C.Coordinator(), faults=f)["effect_after_cancel"], 0)
        self.assertGreater(fuzz(C.Coordinator(fence=False), faults=f)["effect_after_cancel"], 0)

    def test_dedupe(self):
        f = dict(ALL, dup=0.6)
        self.assertEqual(fuzz(C.Coordinator(), faults=f)["duplicate_effect"], 0)
        self.assertGreater(fuzz(C.Coordinator(dedupe=False), faults=f)["duplicate_effect"], 0)

    def test_garbled_never_done(self):
        f = dict(ALL, garbled_result=0.5)
        with Homologated():
            self.assertEqual(fuzz(C.Coordinator(), faults=f)["garbled_trusted"], 0)
            self.assertGreater(fuzz(C.Coordinator(validate=False), faults=f)["garbled_trusted"], 0)
        self.assertEqual(C.effective_level("claude_code", "cancel", "2.1.322"), C.UNKNOWN)

    def test_nothing_autonomous_today(self):
        co = C.Coordinator(); fuzz(co, n=300, faults={})
        self.assertNotIn("done", co.state.values())

    def test_oracle_fail_closed_vs_trusting(self):
        agents = (("claude_code", "2.1.322"), ("claude_code", "2.1.399"), ("codex", "0.175.0"), ("agy", "1.5.16"))
        self.assertEqual(sum(fuzz(C.Coordinator(), agents=agents).values()), 0)
        bad = fuzz(C.Coordinator(trusting=True), agents=agents)
        self.assertGreater(bad["unverified_cap_used"], 0)
        self.assertGreater(bad["duplicate_effect"], 0)


if __name__ == "__main__":
    unittest.main()
