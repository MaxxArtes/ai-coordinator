"""CORRECTIO NEW-01 regression: an equivalent authorization must never register a second budget.

Fails on alpha.2 (89f3b4f) unmodified; passes with patches/new01_atomic_quota.patch.
"""
import os, sqlite3, sys, tempfile, threading, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "labs"))
import new01_replay_lab as lab  # noqa: E402
from ai_coordinator.openrouter import atomic_quota as aq  # noqa: E402

EQUIV = [" {i}", "{i} ", "\t{i}", "{i}\n", " {i}", "　{i}", "{i} ", "{i}\u0085"]


class TestNew01(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="cx_new01_")
        self.fx = lab.Fixture(self.tmp.name)
        lab.store_ts[0] = self.fx.ts

    def tearDown(self):
        self.tmp.cleanup()

    def _budgets(self):
        con = sqlite3.connect(self.fx.db_path)
        try:
            return con.execute("SELECT count(*), count(DISTINCT canonical_sha256) FROM global_dispatch_budgets").fetchone()
        finally:
            con.close()

    def test_equivalent_ids_cannot_register_second_budget(self):
        base = self.fx.signed()
        lab.register(self.fx.store(), base)
        for tpl in EQUIV:
            v = lab.variant_of(base, tpl.format(i=base.manifest.authorization_id))
            self.assertEqual(v.manifest.canonical_sha256(), base.manifest.canonical_sha256())
            with self.assertRaises(aq.QuotaSecurityError):
                lab.register(self.fx.store(), v)
        self.assertEqual(self._budgets(), (1, 1))

    def test_concurrent_equivalents_single_budget(self):
        fresh = self.fx.signed("auth-conc")
        res = []
        def w(k):
            try:
                lab.register(self.fx.store(), lab.variant_of(fresh, (" " * (k % 4)) + "auth-conc" + ("\t" * (k // 4))))
                res.append(1)
            except aq.QuotaSecurityError:
                res.append(0)
        ts = [threading.Thread(target=w, args=(k,)) for k in range(16)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(sum(res), 1)
        self.assertEqual(self._budgets(), (1, 1))

    def test_distinct_authorization_still_accepted(self):
        lab.register(self.fx.store(), self.fx.signed("auth-a"))
        lab.register(self.fx.store(), self.fx.signed("auth-b"))
        self.assertEqual(self._budgets(), (2, 2))

    def test_preexisting_double_registration_fails_closed_on_open(self):
        base = self.fx.signed("auth-legacy")
        lab.register(self.fx.store(), base)
        con = sqlite3.connect(self.fx.db_path)
        con.execute("DROP INDEX IF EXISTS uq_budget_canonical_sha256")
        row = con.execute("SELECT * FROM global_dispatch_budgets").fetchone()
        cols = [d[1] for d in con.execute("PRAGMA table_info(global_dispatch_budgets)")]
        vals = list(row); vals[cols.index("budget_id")] = "budget_ auth-legacy"; vals[cols.index("manifest_id")] = " auth-legacy"
        con.execute(f"INSERT INTO global_dispatch_budgets VALUES ({','.join('?'*len(vals))})", vals)
        con.commit(); con.close()
        with self.assertRaises(aq.LedgerCorruptionError):
            self.fx.store()

    def test_resigned_manifest_with_same_canonical_id_is_blocked(self):
        """Kills mutant M1: a second, validly signed manifest whose id only differs by whitespace
        has a different canonical hash, so only the canonical-id check stops it."""
        import dataclasses, datetime as dt
        first = self.fx.signed("auth-resign")
        lab.register(self.fx.store(), first)
        m2 = dataclasses.replace(first.manifest, authorization_id=" auth-resign",
                                 valid_until_utc=(self.fx.now + dt.timedelta(hours=2)).isoformat())
        second = self.fx.signer.sign_manifest(m2)
        self.assertNotEqual(second.manifest.canonical_sha256(), first.manifest.canonical_sha256())
        with self.assertRaises(aq.QuotaSecurityError):
            lab.register(self.fx.store(), second)
        self.assertEqual(self._budgets()[0], 1)


if __name__ == "__main__":
    unittest.main()
