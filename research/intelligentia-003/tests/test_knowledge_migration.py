"""INTELLIGENTIA 003 - migration, compatibility, invalidation, access control and rollback.

Run against the post-CORRECTIO candidate with patches 0001 + 0002:
    PYTHONPATH=<candidate src> python3 -m pytest -q research/intelligentia-003/tests/test_knowledge_migration.py
Optional: ALPHA2_SRC=<alpha.2 src without patches> enables the old-database compatibility test.
"""
import ast
import hashlib
import json
import os
import pathlib
import random
import sqlite3
import subprocess
import sys
import tempfile
import unittest

import ai_coordinator
from ai_coordinator.knowledge import (
    KnowledgeAccessDenied, KnowledgeConflict, KnowledgeEvidenceLevel, KnowledgeKind, KnowledgePrincipal,
    KnowledgeState, KnowledgeTrust, KnowledgeVisibility, UnifiedKnowledgeCore,
)
from ai_coordinator.knowledge_migration import ENV_OVERRIDE, KnowledgeMigration, resolve_default_trust

SHA1 = hashlib.sha256(b"cfg v1").hexdigest()
SHA2 = hashlib.sha256(b"cfg v2").hexdigest()


class Clock:
    def __init__(self):
        self.t = "2026-12-15T21:00:00+00:00"

    def __call__(self):
        return self.t


class Base(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.sources = {"src/cfg.py": SHA1}
        self.core = UnifiedKnowledgeCore(self.db, default_trust=KnowledgeTrust.INVESTIGATION,
                                         source_resolver=self.sources.get, clock=Clock())
        self.human = KnowledgePrincipal("maxx", "human", frozenset({"P1"}))
        self.sup = KnowledgePrincipal("sup", "supervisor", frozenset({"P1"}))
        self.ag = KnowledgePrincipal("a1", "agent", frozenset({"P1"}))
        self.other = KnowledgePrincipal("b1", "agent", frozenset({"P2"}))
        self.mig = KnowledgeMigration(self.core)

    def decision(self, text):
        e = self.core.capture(self.human, "P1", KnowledgeKind.DECISION, text,
                              visibility=KnowledgeVisibility.PROJECT_SHARED)
        e = self.core.transition(self.human, e["id"], expected_revision=1, new_state="proposed", reason="r")
        return self.core.transition(self.human, e["id"], expected_revision=2, new_state="accepted", reason="ok")

    def reviewed_obs(self, text, evidence=None):
        e = self.core.capture(self.ag, "P1", KnowledgeKind.OBSERVATION, text,
                              visibility=KnowledgeVisibility.PROJECT_SHARED, evidence=evidence)
        return self.core.transition(self.human, e["id"], expected_revision=1, new_state="proposed", reason="r",
                                    new_evidence_level=KnowledgeEvidenceLevel.HUMAN_REVIEWED)

    def legacy_oracle_obs(self, text, ref, sha):
        """Fixture: an oracle-verified record as an older version would have stored it."""
        e = self.core.capture(self.ag, "P1", KnowledgeKind.OBSERVATION, text,
                              visibility=KnowledgeVisibility.PROJECT_SHARED)
        ev = {"source_ref": ref, "oracle_verification": {"artifact_sha256": sha, "task_id": "t1"}}
        self.db.execute("UPDATE knowledge_entries SET evidence_level='oracle_verified', nature='validated_finding',"
                        " evidence_json=? WHERE id=?", (json.dumps(ev), e["id"]))
        self.db.commit()
        return e


class ResolveModeTests(Base):
    def test_01_pre_migration_default_is_investigation(self):
        fresh = sqlite3.connect(":memory:")
        self.assertEqual(resolve_default_trust(fresh, environ={}), KnowledgeTrust.INVESTIGATION)
        self.assertEqual(resolve_default_trust(self.db, environ={}), KnowledgeTrust.INVESTIGATION)

    def test_02_env_override_wins_and_invalid_env_is_ignored(self):
        self.core.set_default_trust(self.sup, KnowledgeTrust.VERIFIED)
        self.assertEqual(resolve_default_trust(self.db, environ={}), KnowledgeTrust.VERIFIED)
        self.assertEqual(resolve_default_trust(self.db, environ={ENV_OVERRIDE: "legacy"}), KnowledgeTrust.LEGACY)
        self.assertEqual(resolve_default_trust(self.db, environ={ENV_OVERRIDE: "anything"}), KnowledgeTrust.VERIFIED)


class MigrationFlowTests(Base):
    def test_03_inventory_counts_what_would_vanish(self):
        self.decision("usar sqlite WAL")
        self.reviewed_obs("cfg.TIMEOUT vale 30")
        self.core.capture(self.ag, "P1", KnowledgeKind.OBSERVATION, "palpite sem revisao",
                          visibility=KnowledgeVisibility.PROJECT_SHARED)
        inv = self.mig.inventory(self.sup)
        self.assertEqual(inv["served_today"], 3)
        self.assertEqual(len(inv["would_vanish"]), 2)  # unbound decision + unbound reviewed observation
        self.assertEqual(inv["verdicts"].get("unverified"), 1)

    def test_04_plan_binds_only_from_stored_evidence(self):
        d = self.decision("usar sqlite WAL")
        o = self.legacy_oracle_obs("cfg.TIMEOUT vale 30", "src/cfg.py", SHA1)
        r = self.reviewed_obs("observacao revisada sem fonte")
        plan = self.mig.plan(self.sup)
        by_id = {b["entry_id"]: b for b in plan["bindings"]}
        self.assertEqual(by_id[d["id"]]["source_ref"], "entry:" + d["id"])
        self.assertEqual(by_id[o["id"]]["source_sha256"], SHA1)
        self.assertTrue(by_id[o["id"]]["current_matches"])
        self.assertEqual([n["entry_id"] for n in plan["needs_source"]], [r["id"]])

    def test_05_stale_plan_is_refused_and_apply_is_logged(self):
        self.decision("usar sqlite WAL")
        plan = self.mig.plan(self.sup)
        self.decision("outra decisao")
        with self.assertRaises(ValueError):
            self.mig.apply_plan(self.sup, plan)
        res = self.mig.apply_plan(self.sup, self.mig.plan(self.sup))
        self.assertEqual(res["bound"], 2)
        self.assertEqual(self.core.migration_log()[-1]["action"], "apply_plan")

    def test_06_switch_gate_and_verified_results_after_apply(self):
        self.decision("usar sqlite WAL")
        self.reviewed_obs("observacao revisada sem fonte")
        self.mig.apply_plan(self.sup, self.mig.plan(self.sup))
        gated = self.mig.switch_to_verified(self.sup)  # 1 of 2 served entries would vanish
        self.assertFalse(gated["switched"])
        self.assertEqual(self.core.stored_default_trust(), None)
        ok = self.mig.switch_to_verified(self.sup, max_vanish_ratio=0.5)
        self.assertTrue(ok["switched"])
        self.assertEqual(resolve_default_trust(self.db, environ={}), KnowledgeTrust.VERIFIED)
        self.assertEqual([e["content"] for e in self.core.find(self.ag, query="sqlite", project_id="P1")],
                         ["usar sqlite WAL"])

    def test_07_rollback_restores_legacy_and_keeps_bindings(self):
        self.decision("usar sqlite WAL")
        self.mig.apply_plan(self.sup, self.mig.plan(self.sup))
        self.mig.switch_to_verified(self.sup)
        bound = self.db.execute("SELECT COUNT(*) FROM knowledge_validity").fetchone()[0]
        self.mig.rollback(self.sup)
        self.assertEqual(resolve_default_trust(self.db, environ={}), KnowledgeTrust.LEGACY)
        core2 = UnifiedKnowledgeCore(self.db, default_trust=resolve_default_trust(self.db, environ={}))
        self.assertEqual(core2.default_trust, KnowledgeTrust.LEGACY)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM knowledge_validity").fetchone()[0], bound)
        actions = [m["action"] for m in self.core.migration_log()]
        self.assertEqual(actions, ["apply_plan", "set_default_trust", "set_default_trust"])
        self.assertTrue(self.core.migration_log()[-1]["detail"]["rollback"])

    def test_08_migration_log_is_append_only(self):
        self.core.set_default_trust(self.sup, KnowledgeTrust.VERIFIED)
        with self.assertRaises(sqlite3.DatabaseError):
            self.db.execute("UPDATE knowledge_migrations SET action='x'")
        with self.assertRaises(sqlite3.DatabaseError):
            self.db.execute("DELETE FROM knowledge_migrations")


class AccessControlTests(Base):
    def test_09_only_supervisor_migrates_or_switches(self):
        for who in (self.ag, self.human):
            with self.assertRaises(KnowledgeAccessDenied):
                self.mig.plan(who)
            with self.assertRaises(KnowledgeAccessDenied):
                self.mig.rollback(who)
            with self.assertRaises(KnowledgeAccessDenied):
                self.core.set_default_trust(who, KnowledgeTrust.LEGACY)
            with self.assertRaises(KnowledgeAccessDenied):
                self.mig.switch_to_verified(who)

    def test_10_inventory_is_scoped_to_the_principal(self):
        self.reviewed_obs("segredo do P1")
        inv = self.mig.inventory(self.other)
        self.assertEqual(inv["total_active"], 0)


class InvalidationTests(Base):
    def test_11_source_change_after_migration_withholds_and_cannot_be_rebound(self):
        o = self.legacy_oracle_obs("cfg.TIMEOUT vale 30", "src/cfg.py", SHA1)
        self.mig.apply_plan(self.sup, self.mig.plan(self.sup))
        self.assertEqual(self.core.find_trusted(self.ag, query="TIMEOUT", project_id="P1")["status"], "known")
        self.sources["src/cfg.py"] = SHA2
        self.assertEqual(self.core.find_trusted(self.ag, query="TIMEOUT", project_id="P1")["withheld"],
                         {"stale_source": 1})
        self.assertEqual(self.core.invalidate_source(self.sup, "src/cfg.py", SHA2), 1)
        self.sources["src/cfg.py"] = SHA1  # reverting the file does not resurrect an invalidated fact
        self.assertEqual(self.core.find_trusted(self.ag, query="TIMEOUT", project_id="P1")["withheld"],
                         {"invalidated": 1})
        with self.assertRaises(KnowledgeConflict):
            self.core.bind_source(self.sup, o["id"], source_ref="src/cfg.py", source_sha256=SHA1)

    def test_12_operational_precedents_respect_bindings_in_verified_mode(self):
        d = self.decision("decisao aceita sem fonte")
        o = self.legacy_oracle_obs("cfg.TIMEOUT vale 30", "src/cfg.py", SHA1)
        self.reviewed_obs("observacao revisada sem fonte")
        legacy = {e["id"] for e in self.core.find_operational_precedents(self.ag, project_id="P1",
                                                                          trust=KnowledgeTrust.LEGACY)}
        self.assertEqual(len(legacy), 3)
        self.core.bind_source(self.sup, o["id"], source_ref="src/cfg.py", source_sha256=SHA1)
        ver = {e["id"] for e in self.core.find_operational_precedents(self.ag, project_id="P1",
                                                                       trust=KnowledgeTrust.VERIFIED)}
        self.assertEqual(ver, {d["id"], o["id"]})
        self.sources["src/cfg.py"] = SHA2
        ver = {e["id"] for e in self.core.find_operational_precedents(self.ag, project_id="P1",
                                                                       trust=KnowledgeTrust.VERIFIED)}
        self.assertEqual(ver, {d["id"]})


class BatchedEquivalenceTests(Base):
    def test_13_batched_labels_equal_per_row_labels(self):
        rnd = random.Random(3)
        ids = []
        for i in range(120):
            e = self.core.capture(self.ag, "P1", KnowledgeKind.OBSERVATION, f"simbolo{i % 9} valor {i}",
                                  visibility=KnowledgeVisibility.PROJECT_SHARED)
            self.core.declare_fact(self.ag, e["id"], fact_kind="constant", fact_key=f"k{i % 15}",
                                   value=str(rnd.randint(0, 2)))
            if i % 4 == 0:
                self.core.transition(self.human, e["id"], expected_revision=1, new_state="proposed", reason="r",
                                     new_evidence_level=KnowledgeEvidenceLevel.HUMAN_REVIEWED)
                self.core.bind_source(self.sup, e["id"], source_ref="src/cfg.py",
                                      source_sha256=SHA1 if i % 8 else SHA2)
            elif i % 7 == 0:
                self.core.transition(self.human, e["id"], expected_revision=1, new_state="rejected", reason="no")
            ids.append(e["id"])
        for q in ("simbolo1", "simbolo4", "valor", ""):
            recs = self.core.find(self.ag, query=q, project_id="P1", include_speculative=True, limit=60,
                                  trust=KnowledgeTrust.LEGACY)
            a = [dict(r) for r in recs]
            b = [dict(r) for r in recs]
            for r in a:
                self.core._label(r)
            self.core._label_many(b)
            self.assertEqual(a, b)
            slow = {}
            for r in recs:
                f = self.core._fact(r["id"])
                if f is None:
                    continue
                rows = self.db.execute(
                    "SELECT f.value_digest, e.id FROM knowledge_facts f JOIN knowledge_entries e ON e.id=f.entry_id"
                    " WHERE f.fact_kind=? AND f.fact_key=? AND e.state NOT IN ('rejected','archived','superseded')",
                    (f["fact_kind"], f["fact_key"])).fetchall()
                if len({x[0] for x in rows}) > 1:
                    slow[(f["fact_kind"], f["fact_key"])] = sorted(x[1] for x in rows)
            self.assertEqual(self.core._contradictions(self.ag, recs), slow)


class CallerAuditTests(unittest.TestCase):
    def test_14_every_product_caller_of_find_states_its_trust_mode(self):
        """After the switch, a caller that omits ``trust`` silently gets facts only."""
        root = pathlib.Path(ai_coordinator.__file__).parent
        offenders = []
        for path in root.rglob("*.py"):
            if path.name == "knowledge.py":
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                        and node.func.attr in ("find", "find_operational_precedents")):
                    base = ast.unparse(node.func.value)
                    if "core" in base or "knowledge" in base:
                        if not any(k.arg == "trust" for k in node.keywords):
                            offenders.append(f"{path.name}:{node.lineno}:{base}")
        self.assertEqual(offenders, [])


class MutationGapTests(Base):
    """Added after E12: tests for the three non-equivalent survivors (M04, M06, M10)."""

    def test_16_rollback_never_goes_to_verified(self):
        with self.assertRaises(ValueError):
            self.mig.rollback(self.sup, to=KnowledgeTrust.VERIFIED)

    def test_17_plan_keeps_the_recorded_sha_when_the_source_changed(self):
        o = self.legacy_oracle_obs("cfg.TIMEOUT vale 30", "src/cfg.py", SHA1)
        self.sources["src/cfg.py"] = SHA2
        plan = self.mig.plan(self.sup)
        b = [x for x in plan["bindings"] if x["entry_id"] == o["id"]][0]
        self.assertEqual(b["source_sha256"], SHA1)
        self.assertFalse(b["current_matches"])
        self.mig.apply_plan(self.sup, plan)
        self.assertEqual(self.core.find_trusted(self.ag, query="TIMEOUT", project_id="P1")["withheld"],
                         {"stale_source": 1})

    def test_18_contradiction_check_does_not_read_other_projects(self):
        sup2 = KnowledgePrincipal("sup", "supervisor", frozenset({"P1", "P2"}))
        mine = self.core.capture(self.ag, "P1", KnowledgeKind.OBSERVATION, "cfg.TIMEOUT vale 30",
                                 visibility=KnowledgeVisibility.PROJECT_SHARED)
        self.core.declare_fact(self.ag, mine["id"], fact_kind="constant", fact_key="cfg.TIMEOUT", value="30")
        theirs = self.core.capture(self.other, "P2", KnowledgeKind.OBSERVATION, "cfg.TIMEOUT vale 99",
                                   visibility=KnowledgeVisibility.PROJECT_SHARED)
        self.core.declare_fact(self.other, theirs["id"], fact_kind="constant", fact_key="cfg.TIMEOUT", value="99")
        obs = self.core.find_observations(self.ag, query="TIMEOUT", project_id="P1")
        self.assertEqual(obs["contradictions"], [])
        self.assertFalse(obs["entries"][0]["contradicted"])
        both = self.core.find_observations(sup2, query="TIMEOUT")
        self.assertEqual(len(both["contradictions"]), 1)


@unittest.skipUnless(os.environ.get("ALPHA2_SRC"), "ALPHA2_SRC not set")
class OldDatabaseCompatibilityTests(unittest.TestCase):
    def test_15_alpha2_database_opens_and_reads_the_same(self):
        """A database written by unpatched alpha.2 code: same legacy results, verified hides, migration restores."""
        tmp = tempfile.mkdtemp()
        dbp = os.path.join(tmp, "k.db")
        writer = r'''
import sqlite3, sys, json
from ai_coordinator.knowledge import *
db = sqlite3.connect(sys.argv[1]); db.row_factory = sqlite3.Row
c = UnifiedKnowledgeCore(db)
h = KnowledgePrincipal("maxx", "human", frozenset({"P1"})); a = KnowledgePrincipal("a1", "agent", frozenset({"P1"}))
for i in range(30):
    e = c.capture(a if i % 3 else h, "P1", KnowledgeKind.DECISION if i % 5 == 0 else KnowledgeKind.OBSERVATION,
                  f"registro {i} tema{i % 4}", visibility=KnowledgeVisibility.PROJECT_SHARED)
    if i % 5 == 0:
        e = c.transition(h, e["id"], expected_revision=1, new_state="proposed", reason="r")
        c.transition(h, e["id"], expected_revision=2, new_state="accepted", reason="ok")
db.commit()
out = {q: [r["id"] for r in c.find(a, query=q, project_id="P1", limit=50)] for q in ("tema1", "registro", "")}
print(json.dumps(out))
'''
        env = dict(os.environ, PYTHONPATH=os.environ["ALPHA2_SRC"])
        res = subprocess.run([sys.executable, "-c", writer, dbp], capture_output=True, text=True, env=env, check=True, cwd=tmp)
        before = json.loads(res.stdout)
        db = sqlite3.connect(dbp)
        db.row_factory = sqlite3.Row
        self.assertEqual(resolve_default_trust(db, environ={}), KnowledgeTrust.INVESTIGATION)
        core = UnifiedKnowledgeCore(db, default_trust=resolve_default_trust(db, environ={}))
        a = KnowledgePrincipal("a1", "agent", frozenset({"P1"}))
        sup = KnowledgePrincipal("sup", "supervisor", frozenset({"P1"}))
        for q, ids in before.items():
            self.assertEqual([r["id"] for r in core.find(a, query=q, project_id="P1", limit=50,
                                                         trust=KnowledgeTrust.LEGACY)], ids)
            self.assertEqual([r["id"] for r in core.find(a, query=q, project_id="P1", limit=50)], ids)
        self.assertEqual(core.find(a, query="tema0", project_id="P1", trust=KnowledgeTrust.VERIFIED), [])
        mig = KnowledgeMigration(core)
        self.assertEqual(mig.apply_plan(sup, mig.plan(sup))["bound"], 6)
        got = core.find(a, query="tema0", project_id="P1", trust=KnowledgeTrust.VERIFIED, limit=50)
        self.assertEqual(len(got), 2)  # decisions 0, 20 in tema0 group (i % 4 == 0 and i % 5 == 0)


if __name__ == "__main__":
    unittest.main()
