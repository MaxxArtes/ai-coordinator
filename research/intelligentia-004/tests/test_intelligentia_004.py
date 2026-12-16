import os, shutil, sys, tempfile, unittest
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "prototypes"))
import context_pack as P

SRC = '''X = 1


def alpha(a, b):
    return a + b


def beta(c):
    return c
'''


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); open(os.path.join(self.d, "m.py"), "w").write(SRC)
        self.ws = P.Workspace(self.d)
        self.f = {"fid": 1, "kind": "sig", "name": "alpha", "file": "m.py", "line": 4, "key": "m.py::alpha@4"}
        self.v = self.ws.locate(self.f)[2]

    def tearDown(self):
        shutil.rmtree(self.d)

    def edit(self, old, new):
        p = os.path.join(self.d, "m.py"); s = open(p).read(); open(p, "w").write(s.replace(old, new))

    def test_range_hash_survives_unrelated_edit_file_sha_does_not(self):
        m = P.Memory(); m.write(self.f, self.v, self.ws)
        self.edit("return c", "return c  # cosmetic")
        self.assertIsNone(m.lookup(self.f, self.ws, "file_sha"))
        self.assertEqual(m.lookup(self.f, self.ws, "range_hash"), self.v)

    def test_value_change_invalidates_both_but_not_control(self):
        m = P.Memory(); m.write(self.f, self.v, self.ws)
        self.edit("def alpha(a, b)", "def alpha(a, b2)")
        self.assertIsNone(m.lookup(self.f, self.ws, "file_sha"))
        self.assertIsNone(m.lookup(self.f, self.ws, "range_hash"))
        self.assertEqual(m.lookup(self.f, self.ws, "none"), self.v)  # stale answer: the control's failure

    def test_conflict_falls_back_and_unverified_ignored(self):
        m = P.Memory(); m.write(self.f, self.v, self.ws)
        m.write(self.f, "wrong", self.ws, verified=False, writer="other")
        self.assertEqual(m.lookup(self.f, self.ws, "range_hash"), self.v)
        self.assertEqual(m.lookup(self.f, self.ws, "lww"), "wrong")
        m.write(self.f, "other_verified", self.ws)
        self.assertIsNone(m.lookup(self.f, self.ws, "range_hash"))  # two verified values: read instead

    def test_budget_never_exceeded_and_missing_facts_fall_back(self):
        facts = [self.f, {"fid": 2, "kind": "sig", "name": "beta", "file": "m.py", "line": 8, "key": "m.py::beta@8"}]
        defs = {"alpha": [("m.py", 4, 5)], "beta": [("m.py", 8, 9)]}
        for budget in (0, 20, 60, 120, 10**6):
            r = P.build("budgeted", facts, self.ws, defs, P.Memory(), budget, "range_hash")
            self.assertLessEqual(r["context_bytes"], budget)
            self.assertEqual(len(r["covered"]) + len(r["fallbacks"]), 2)


if __name__ == "__main__":
    unittest.main()
