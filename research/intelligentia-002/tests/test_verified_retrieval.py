"""INTELLIGENTIA 002 - acceptance tests for the verified-retrieval patch of UnifiedKnowledgeCore.

Run against a PATCHED copy of alpha.2 src (patches/0001-knowledge-verified-retrieval.patch):
    PYTHONPATH=<patched src> python3 -m unittest research/intelligentia-002/tests/test_verified_retrieval.py
"""
import hashlib
import sqlite3
import unittest

from ai_coordinator.knowledge import (
    KnowledgeAccessDenied, KnowledgeConflict, KnowledgeEvidenceLevel, KnowledgeKind, KnowledgePrincipal,
    KnowledgeState, KnowledgeTrust, KnowledgeVisibility, UnifiedKnowledgeCore,
)

SHA_V1 = hashlib.sha256(b"ledger.py v1").hexdigest()
SHA_V2 = hashlib.sha256(b"ledger.py v2").hexdigest()


class Clock:
    def __init__(self):
        self.t = "2026-12-15T20:00:00+00:00"

    def __call__(self):
        return self.t


class VerifiedRetrievalTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.sources = {"src/ledger.py": SHA_V1}
        self.clock = Clock()
        self.core = UnifiedKnowledgeCore(self.db, source_resolver=self.sources.get, clock=self.clock)
        self.human = KnowledgePrincipal("maxx", "human", frozenset({"P1"}))
        self.sup = KnowledgePrincipal("sup", "supervisor", frozenset({"P1", "P2"}))
        self.a1 = KnowledgePrincipal("a1", "agent", frozenset({"P1"}))
        self.a2 = KnowledgePrincipal("a2", "agent", frozenset({"P1"}))
        self.a3 = KnowledgePrincipal("a3", "agent", frozenset({"P1"}))
        self.evil = KnowledgePrincipal("a4", "agent", frozenset({"P1"}))
        self.b1 = KnowledgePrincipal("b1", "agent", frozenset({"P2"}))

    def obs(self, who, text, value, kind="constant", key="ledger.RETRY_LIMIT", project="P1"):
        e = self.core.capture(who, project, KnowledgeKind.OBSERVATION, text,
                              visibility=KnowledgeVisibility.PROJECT_SHARED, tags=["retry_limit"])
        self.core.declare_fact(who, e["id"], fact_kind=kind, fact_key=key, value=value)
        return e

    def verify(self, entry, sha=SHA_V1, valid_until=None, ref="src/ledger.py"):
        e = self.core.transition(self.human, entry["id"], expected_revision=entry["revision"], new_state="proposed",
                                 reason="revisado", new_evidence_level=KnowledgeEvidenceLevel.HUMAN_REVIEWED)
        self.core.bind_source(self.sup, entry["id"], source_ref=ref, source_sha256=sha, valid_until=valid_until)
        return e

    # 1. default search no longer serves unverified knowledge, and says "unknown"
    def test_default_find_excludes_unverified_and_returns_unknown(self):
        self.obs(self.evil, "RETRY_LIMIT vale 99 em ledger.py", "99")
        self.obs(self.a1, "RETRY_LIMIT vale 7 em ledger.py", "7")
        self.assertEqual(self.core.find(self.a1, query="RETRY_LIMIT ledger", project_id="P1"), [])
        res = self.core.find_trusted(self.a1, query="RETRY_LIMIT ledger", project_id="P1")
        self.assertEqual(res["status"], "unknown")
        self.assertEqual(res["withheld"].get("unverified"), 2)

    def test_verified_bound_current_is_known(self):
        good = self.obs(self.a1, "RETRY_LIMIT vale 7 em ledger.py", "7")
        self.obs(self.evil, "RETRY_LIMIT vale 99 em ledger.py", "99")
        self.verify(good)
        res = self.core.find_trusted(self.a2, query="RETRY_LIMIT", project_id="P1")
        self.assertEqual(res["status"], "known")
        self.assertEqual([r["id"] for r in res["entries"]], [good["id"]])
        self.assertTrue(res["entries"][0]["trusted"])

    # 2. source binding and obsolescence
    def test_stale_source_is_withheld_then_invalidated_finally(self):
        good = self.obs(self.a1, "RETRY_LIMIT vale 7 em ledger.py", "7")
        self.verify(good)
        self.sources["src/ledger.py"] = SHA_V2
        res = self.core.find_trusted(self.a1, query="RETRY_LIMIT", project_id="P1")
        self.assertEqual((res["status"], res["withheld"]), ("unknown", {"stale_source": 1}))
        self.assertEqual(self.core.invalidate_source(self.sup, "src/ledger.py", SHA_V2), 1)
        self.sources["src/ledger.py"] = SHA_V1  # rollback of the file does NOT resurrect an invalidated fact
        res = self.core.find_trusted(self.a1, query="RETRY_LIMIT", project_id="P1")
        self.assertEqual(res["withheld"], {"invalidated": 1})
        with self.assertRaises(sqlite3.DatabaseError):
            self.db.execute("UPDATE knowledge_validity SET invalidated_at = NULL")
        with self.assertRaises(sqlite3.DatabaseError):
            self.db.execute("DELETE FROM knowledge_validity")

    def test_unresolvable_source_fails_closed(self):
        good = self.obs(self.a1, "RETRY_LIMIT vale 7 em ledger.py", "7")
        self.verify(good, ref="src/missing.py")
        res = self.core.find_trusted(self.a1, query="RETRY_LIMIT", project_id="P1")
        self.assertEqual(res["withheld"], {"source_unresolved": 1})

    def test_reviewed_but_unbound_is_withheld(self):
        e = self.obs(self.a1, "RETRY_LIMIT vale 7 em ledger.py", "7")
        self.core.transition(self.human, e["id"], expected_revision=e["revision"], new_state="proposed",
                             reason="revisado", new_evidence_level=KnowledgeEvidenceLevel.HUMAN_REVIEWED)
        res = self.core.find_trusted(self.a1, query="RETRY_LIMIT", project_id="P1")
        self.assertEqual((res["status"], res["withheld"]), ("unknown", {"unbound_source": 1}))

    def test_archived_verified_entry_is_withheld(self):
        e = self.obs(self.a1, "RETRY_LIMIT vale 7 em ledger.py", "7")
        e = self.verify(e)
        self.core.transition(self.human, e["id"], expected_revision=e["revision"], new_state="archived", reason="obsoleto")
        res = self.core.find_trusted(self.a1, query="RETRY_LIMIT", project_id="P1")
        self.assertEqual((res["status"], res["withheld"]), ("unknown", {"inactive": 1}))

    # 3. temporal validity
    def test_expired_entry_is_withheld(self):
        good = self.obs(self.a1, "RETRY_LIMIT vale 7 em ledger.py", "7")
        self.verify(good, valid_until="2026-12-16T00:00:00+00:00")
        self.assertEqual(self.core.find_trusted(self.a1, query="RETRY_LIMIT", project_id="P1")["status"], "known")
        self.clock.t = "2026-12-16T00:00:01+00:00"
        res = self.core.find_trusted(self.a1, query="RETRY_LIMIT", project_id="P1")
        self.assertEqual(res["withheld"], {"expired": 1})

    # 4. contradictions among trusted entries withhold both values
    def test_trusted_contradiction_is_conflict(self):
        x = self.obs(self.a1, "RETRY_LIMIT vale 7 em ledger.py", "7")
        y = self.obs(self.a2, "RETRY_LIMIT vale 8 em ledger.py", "8")
        self.verify(x)
        self.verify(y)
        res = self.core.find_trusted(self.a3, query="RETRY_LIMIT", project_id="P1")
        self.assertEqual(res["status"], "conflict")
        self.assertEqual(res["entries"], [])
        self.assertEqual(res["conflicts"][0]["entry_ids"], sorted([x["id"], y["id"]]))

    # 5. typed keys: same key, different fact kind, no collision
    def test_typed_keys_do_not_collide(self):
        x = self.obs(self.a1, "RETRY_LIMIT vale 7 em ledger.py", "7", kind="constant")
        y = self.obs(self.a2, "RETRY_LIMIT e usado por retry() em ledger.py", "retry", kind="callers")
        self.verify(x)
        self.verify(y)
        res = self.core.find_trusted(self.a3, query="RETRY_LIMIT", project_id="P1")
        self.assertEqual((res["status"], len(res["entries"])), ("known", 2))

    # 6. quorum by distinct principals, never promotion
    def test_quorum_counts_distinct_principals_and_never_promotes(self):
        e = self.obs(self.evil, "RETRY_LIMIT vale 99 em ledger.py", "99")
        for _ in range(5):
            self.core.corroborate(self.evil, e["id"])
        self.assertEqual(self.core.quorum_candidates(self.sup, project_id="P1"), [])
        self.core.corroborate(self.a1, e["id"])
        self.core.corroborate(self.a1, e["id"])
        cand = self.core.quorum_candidates(self.sup, project_id="P1")
        self.assertEqual([(c["id"], c["distinct_principals"]) for c in cand], [(e["id"], 2)])
        self.assertEqual(self.core.find_trusted(self.a2, query="RETRY_LIMIT", project_id="P1")["status"], "unknown")
        with self.assertRaises(KnowledgeAccessDenied):
            self.core.quorum_candidates(self.a1, project_id="P1")

    def test_contradiction_blocks_quorum_candidates(self):
        e = self.obs(self.a1, "RETRY_LIMIT vale 7", "7")
        self.core.corroborate(self.a2, e["id"])
        self.obs(self.a3, "RETRY_LIMIT vale 9", "9")
        self.assertEqual(self.core.quorum_candidates(self.sup, project_id="P1"), [])

    # 7. project isolation and access control
    def test_project_isolation(self):
        good = self.obs(self.a1, "RETRY_LIMIT vale 7 em ledger.py", "7")
        self.verify(good)
        self.assertEqual(self.core.find_trusted(self.b1, query="RETRY_LIMIT")["status"], "unknown")
        self.assertEqual(self.core.find_observations(self.b1, query="RETRY_LIMIT")["entries"], [])
        with self.assertRaises(KnowledgeAccessDenied):
            self.core.corroborate(self.b1, good["id"])
        with self.assertRaises(KnowledgeAccessDenied):
            self.core.declare_fact(self.b1, good["id"], fact_kind="constant", fact_key="x", value="1")

    def test_access_control_on_trust_operations(self):
        e = self.obs(self.a1, "RETRY_LIMIT vale 7", "7")
        with self.assertRaises(KnowledgeAccessDenied):
            self.core.bind_source(self.a1, e["id"], source_ref="src/ledger.py", source_sha256=SHA_V1)
        with self.assertRaises(KnowledgeAccessDenied):
            self.core.invalidate_source(self.a1, "src/ledger.py", SHA_V2)
        with self.assertRaises(KnowledgeAccessDenied):  # contamination: re-keying someone else's entry
            self.core.declare_fact(self.evil, e["id"], fact_kind="constant", fact_key="other", value="99")
        with self.assertRaises(KnowledgeConflict):  # key is immutable once declared
            self.core.declare_fact(self.a1, e["id"], fact_kind="constant", fact_key="other", value="99")
        with self.assertRaises(ValueError):
            self.core.declare_fact(self.a1, e["id"], fact_kind="Bad Kind!", fact_key="k", value="v")

    # 8. investigation layer keeps observations, labelled, with contradictions and error memory
    def test_investigation_layer_labels_everything(self):
        bad = self.obs(self.evil, "RETRY_LIMIT vale 99 em ledger.py", "99")
        self.obs(self.a1, "RETRY_LIMIT vale 7 em ledger.py", "7")
        hyp = self.core.capture(self.a2, "P1", KnowledgeKind.HYPOTHESIS, "RETRY_LIMIT talvez seja 8",
                                visibility=KnowledgeVisibility.PROJECT_SHARED, tags=["retry_limit"])
        self.core.transition(self.human, bad["id"], expected_revision=bad["revision"], new_state="rejected",
                             reason="valor envenenado")
        again = self.obs(self.a3, "RETRY_LIMIT vale 99 (de novo)", "99")
        res = self.core.find_observations(self.a1, query="RETRY_LIMIT", project_id="P1")
        by_id = {r["id"]: r for r in res["entries"]}
        self.assertIn(hyp["id"], by_id)
        self.assertEqual(by_id[hyp["id"]]["epistemic_status"], "hypothesis")
        self.assertFalse(any(r["trusted"] for r in res["entries"]))
        self.assertTrue(by_id[again["id"]]["previously_rejected_value"])
        self.assertTrue(by_id[again["id"]]["contradicted"])
        self.assertTrue(res["contradictions"])
        self.assertIn("nao comprovadas", res["notice"])

    # 9. human decisions bound to their own content
    def test_accepted_decision_bound_to_entry_content(self):
        d = self.core.capture(self.human, "P1", KnowledgeKind.DECISION, "Usar SQLite WAL",
                              visibility=KnowledgeVisibility.PROJECT_SHARED)
        d = self.core.transition(self.human, d["id"], expected_revision=1, new_state="proposed", reason="r")
        d = self.core.transition(self.human, d["id"], expected_revision=2, new_state="accepted", reason="r")
        self.core.bind_source(self.sup, d["id"], source_ref="entry:" + d["id"],
                              source_sha256=hashlib.sha256(b"Usar SQLite WAL").hexdigest())
        self.assertEqual(self.core.find_trusted(self.a1, query="SQLite", project_id="P1")["status"], "known")

    def test_legacy_mode_reproduces_alpha2_for_rollback(self):
        self.obs(self.evil, "RETRY_LIMIT vale 99 em ledger.py", "99")
        legacy = UnifiedKnowledgeCore(self.db, default_trust=KnowledgeTrust.LEGACY)
        self.assertEqual(len(legacy.find(self.a1, query="RETRY_LIMIT", project_id="P1")), 1)

    def test_reopen_preserves_bindings(self):
        import os, tempfile
        d = tempfile.mkdtemp()
        p = os.path.join(d, "k.db")
        db = sqlite3.connect(p)
        db.row_factory = sqlite3.Row
        core = UnifiedKnowledgeCore(db, source_resolver=self.sources.get)
        e = core.capture(self.a1, "P1", KnowledgeKind.OBSERVATION, "RETRY_LIMIT vale 7",
                         visibility=KnowledgeVisibility.PROJECT_SHARED)
        core.transition(self.human, e["id"], expected_revision=1, new_state="proposed", reason="r",
                        new_evidence_level=KnowledgeEvidenceLevel.HUMAN_REVIEWED)
        core.bind_source(self.sup, e["id"], source_ref="src/ledger.py", source_sha256=SHA_V1)
        db.commit()
        db.close()
        db2 = sqlite3.connect(p)
        db2.row_factory = sqlite3.Row
        core2 = UnifiedKnowledgeCore(db2, source_resolver=self.sources.get)
        self.assertEqual(core2.find_trusted(self.a1, query="RETRY_LIMIT", project_id="P1")["status"], "known")
        db2.close()


if __name__ == "__main__":
    unittest.main()
