"""Regression controls for the robustness fixtures."""
import unittest

from experiments.cp3_admission import Job, verify
from experiments.cp5_supervision import simulate


class HoldoutTests(unittest.TestCase):
    def test_auditor_rejects_second_execution_after_release(self):
        job = Job(0, 0, 1, 1, None, 5, True, 100)
        trace = [(0, "start", 0, 1), (1, "finish", 0, 1), (1, "release", 0, 1),
                 (1, "start", 0, 1), (2, "release", 0, 1)]
        with self.assertRaises(AssertionError):
            verify(0, "missing", trace, jobs=[job])

    def test_grouped_alerts_have_same_approvals_and_critical_alerts(self):
        for availability in ("steady", "limited", "intermittent"):
            individual = simulate(48400, .4, availability, "individual", "neutral")
            grouped = simulate(48400, .4, availability, "grouped", "neutral")
            self.assertLess(grouped["alerts"], individual["alerts"])
            for key in ("approved", "critical_alerts", "critical_approved", "critical_p95"):
                self.assertEqual(grouped[key], individual[key], key)


if __name__ == "__main__":
    unittest.main()
