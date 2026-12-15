"""CORRECTIO NEW-03 regression: a committed checkpoint is never reported as failure; mirrors are monotonic.
Windows sharing violations are simulated (PermissionError on replace). Real Windows run still required.
"""
import json, tempfile, threading, time, unittest
from pathlib import Path
from ai_coordinator import storage as st


class TestNew03(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="cx_new03_")
        self.root = Path(self.tmp.name) / "data"; proj = Path(self.tmp.name) / "p"; proj.mkdir()
        self.s = st.Store(self.root); self.t = self.s.new(proj, "NEW-03")
        self._orig = Path.replace

    def tearDown(self):
        Path.replace = self._orig
        self.s.db.close(); self.tmp.cleanup()

    def _fail_replace(self, times):
        orig, n = self._orig, {"n": 0}
        def f(p, target):
            if str(target).endswith("state.json") and n["n"] < times:
                n["n"] += 1; raise PermissionError(13, "simulated sharing violation", str(target))
            return orig(p, target)
        Path.replace = f

    def _disk(self):
        return json.loads((self.root / "tasks" / self.t["id"] / "state.json").read_text(encoding="utf-8"))["revision"]

    def _db(self):
        return self.s.db.execute("SELECT revision FROM tasks WHERE id=?", (self.t["id"],)).fetchone()[0]

    def test_transient_sharing_violation_is_not_reported_as_failure(self):
        self._fail_replace(1)
        r = self.s.checkpoint(self.t["id"], self.t["revision"], {"summary": "x"})
        self.assertEqual(r["revision"], self._db()); self.assertEqual(self._disk(), self._db())

    def test_persistent_mirror_failure_reports_committed_with_stale_mirror(self):
        self._fail_replace(100)
        r = self.s.checkpoint(self.t["id"], self.t["revision"], {"summary": "x"})
        self.assertEqual(r["revision"], self.t["revision"] + 1)
        self.assertEqual(self._db(), r["revision"])
        Path.replace = self._orig
        self.s.reconcile_task_mirrors()
        self.assertEqual(self._disk(), self._db())

    def test_old_revision_never_overwrites_new_mirror(self):
        sb = st.Store(self.root); orig = st.Store.mirror; sa = self.s
        def slow(self_, v):
            if self_ is sa: time.sleep(0.3)
            return orig(self_, v)
        st.Store.mirror = slow
        try:
            th = threading.Thread(target=lambda: sa.checkpoint(self.t["id"], self.t["revision"], {"summary": "A"}))
            th.start(); time.sleep(0.1)
            sb.checkpoint(self.t["id"], self.t["revision"] + 1, {"summary": "B"}); th.join()
        finally:
            st.Store.mirror = orig; sb.db.close()
        self.assertEqual(self._db(), self.t["revision"] + 2)
        self.assertEqual(self._disk(), self._db())


if __name__ == "__main__":
    unittest.main()
