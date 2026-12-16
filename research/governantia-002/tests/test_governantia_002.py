import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import sched as S

REC = ("calib", "cpu", "share")


class T(unittest.TestCase):
    def test_deterministic_with_fixed_seed(self):
        self.assertEqual(S.run(3, "base", "gov", "bad", REC), S.run(3, "base", "gov", "bad", REC))

    def test_every_task_finishes_and_budget_never_overspent(self):
        for sc in S.SCEN:
            for pol in ("fifo", "edf_a05", "edf_cap", "gov"):
                r = S.run(5, sc, pol, "bad", REC if pol == "gov" else None)
                self.assertEqual(r["done"], r["n"], (sc, pol))
                self.assertEqual(r["budget_over"], 0, (sc, pol))

    def test_cpu_guard_cuts_overload(self):
        on = S.run(2, "cpu_tight", "gov", "good", REC)["cpu_over"]
        off = S.run(2, "cpu_tight", "gov", "good", ("calib", "share"))["cpu_over"]
        self.assertLess(on, off / 10)

    def test_deadline_flood_hurts_honest_work_less_with_governance(self):
        gov = sum(S.run(s, "adv_deadline", "gov", "good", REC)["miss"] for s in range(4))
        edf = sum(S.run(s, "adv_deadline", "edf_a05", "good")["miss"] for s in range(4))
        self.assertLess(gov, edf)

    def test_gov_with_no_components_equals_edf_a05(self):
        a = S.run(7, "base", "gov", "bad", ()); b = S.run(7, "base", "edf_a05", "bad")
        for k in ("miss", "max_wait", "makespan"):
            self.assertEqual(a[k], b[k])


if __name__ == "__main__":
    unittest.main()
