"""DUET-102 / P-N102: a troca global para busca verificada conta todas as entradas ativas
e o limite max_vanish_ratio é validado."""
import sqlite3
import unittest

from ai_coordinator.knowledge import (KnowledgeEvidenceLevel, KnowledgeKind, KnowledgePrincipal,
                                      KnowledgeTrust, KnowledgeVisibility, UnifiedKnowledgeCore)
from ai_coordinator.knowledge_migration import KnowledgeMigration, resolve_default_trust


class Clock:
    def __call__(self):
        return "2026-12-15T21:00:00+00:00"


class N102(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.core = UnifiedKnowledgeCore(self.db, default_trust=KnowledgeTrust.INVESTIGATION,
                                         source_resolver={}.get, clock=Clock())
        self.human = KnowledgePrincipal("maxx", "human", frozenset({"P1", "P2"}))
        self.a1 = KnowledgePrincipal("a1", "agent", frozenset({"P1"}))
        self.a2 = KnowledgePrincipal("a2", "agent", frozenset({"P2"}))
        self.sup1 = KnowledgePrincipal("sup", "supervisor", frozenset({"P1"}))
        self.sup_all = KnowledgePrincipal("sup", "supervisor", frozenset({"P1", "P2"}))
        self.mig = KnowledgeMigration(self.core)
        self.core.capture(self.a1, "P1", KnowledgeKind.OBSERVATION, "nota livre P1",
                          visibility=KnowledgeVisibility.PROJECT_SHARED)

    def reviewed(self, agent, proj, text, vis=KnowledgeVisibility.PROJECT_SHARED):
        who = self.human if vis == KnowledgeVisibility.PRIVATE_HUMAN else agent
        e = self.core.capture(who, proj, KnowledgeKind.OBSERVATION, text, visibility=vis)
        return self.core.transition(self.human, e["id"], expected_revision=1, new_state="proposed", reason="r",
                                    new_evidence_level=KnowledgeEvidenceLevel.HUMAN_REVIEWED)

    def mode(self):
        return resolve_default_trust(self.db, environ={})

    def test_01_project_outside_supervisor_scope_blocks_switch(self):
        for i in range(4):
            self.reviewed(self.a2, "P2", f"regra P2 {i}")
        res = self.mig.switch_to_verified(self.sup1, max_vanish_ratio=0.0)
        self.assertFalse(res["switched"])
        self.assertEqual(res["global"]["would_vanish"], 4)
        self.assertEqual(self.mode(), KnowledgeTrust.INVESTIGATION)

    def test_02_global_count_exposes_no_unreadable_ids(self):
        e = self.reviewed(self.a2, "P2", "regra secreta P2")
        res = self.mig.switch_to_verified(self.sup1, max_vanish_ratio=0.0)
        self.assertNotIn(e["id"], repr(res))
        self.assertNotIn("secreta", repr(res))

    def test_03_nothing_vanishes_switch_happens(self):
        res = self.mig.switch_to_verified(self.sup1, max_vanish_ratio=0.0)
        self.assertTrue(res["switched"])
        self.assertEqual(self.mode(), KnowledgeTrust.VERIFIED)

    def test_04_private_human_entry_counts(self):
        self.reviewed(None, "P1", "regra privada", vis=KnowledgeVisibility.PRIVATE_HUMAN)
        res = self.mig.switch_to_verified(self.sup_all, max_vanish_ratio=0.0)
        self.assertFalse(res["switched"])
        self.assertEqual(res["global"]["would_vanish"], 1)

    def test_05_nan_threshold_refused(self):
        self.reviewed(self.a2, "P2", "regra P2")
        with self.assertRaises(ValueError):
            self.mig.switch_to_verified(self.sup_all, max_vanish_ratio=float("nan"))
        self.assertEqual(self.mode(), KnowledgeTrust.INVESTIGATION)

    def test_06_bool_threshold_refused(self):
        with self.assertRaises(ValueError):
            self.mig.switch_to_verified(self.sup_all, max_vanish_ratio=True)

    def test_07_out_of_range_and_text_refused(self):
        for bad in (-0.1, 1.5, float("inf"), "0.5", None):
            with self.assertRaises(ValueError, msg=repr(bad)):
                self.mig.switch_to_verified(self.sup_all, max_vanish_ratio=bad)
        self.assertEqual(self.mode(), KnowledgeTrust.INVESTIGATION)

    def test_08_threshold_one_allows(self):
        self.reviewed(self.a2, "P2", "regra P2")
        res = self.mig.switch_to_verified(self.sup1, max_vanish_ratio=1.0)
        self.assertTrue(res["switched"])

    def test_09_force_logs_global_counts(self):
        for i in range(2):
            self.reviewed(self.a2, "P2", f"regra P2 {i}")
        res = self.mig.switch_to_verified(self.sup1, max_vanish_ratio=0.0, force=True)
        self.assertTrue(res["switched"])
        detail = self.core.migration_log()[-1]["detail"]
        self.assertEqual(detail["would_vanish"], 2)
        self.assertEqual(detail["would_vanish_readable"], 0)
        self.assertTrue(detail["forced"])

    def test_10_partial_threshold_uses_global_ratio(self):
        # 2 de 4 servidas somem no total (50%); o supervisor do P1 vê 0%
        self.core.capture(self.a2, "P2", KnowledgeKind.OBSERVATION, "nota P2",
                          visibility=KnowledgeVisibility.PROJECT_SHARED)
        for i in range(2):
            self.reviewed(self.a2, "P2", f"regra P2 {i}")
        self.assertFalse(self.mig.switch_to_verified(self.sup1, max_vanish_ratio=0.4)["switched"])
        self.assertTrue(self.mig.switch_to_verified(self.sup1, max_vanish_ratio=0.5)["switched"])


    def test_11_speculative_drafts_do_not_dilute_ratio(self):
        # servidas: nota P1 e a regra revisada do P2 (50% somem); hipóteses não contam
        self.reviewed(self.a2, "P2", "regra P2")
        for i in range(2):
            self.core.capture(self.a2, "P2", KnowledgeKind.HYPOTHESIS, f"talvez {i}",
                              visibility=KnowledgeVisibility.PROJECT_SHARED)
        res = self.mig.switch_to_verified(self.sup1, max_vanish_ratio=0.4)
        self.assertFalse(res["switched"])
        self.assertEqual(res["global"]["served"], 2)


if __name__ == "__main__":
    unittest.main()
