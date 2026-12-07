import unittest

from experiments.approval_fairness import evaluate, POLICIES, Request, run


class ApprovalFairnessTest(unittest.TestCase):
    def test_expired_work_is_never_reviewed(self):
        result = evaluate([[Request(0, 0, 1)] * 3], POLICIES["fifo8"])
        self.assertEqual((result["completed"], result["expired"]), (2, 1))

    def test_round_robin_uses_other_mission_under_load(self):
        load = [[Request(0, 0, 2)] * 7 + [Request(1, 0, 1)]]
        self.assertEqual(evaluate(load, POLICIES["rr8"])["quiet_rate"], 1)
        self.assertEqual(evaluate(load, POLICIES["fifo8"])["quiet_rate"], 0)

    def test_limits_and_outcome_conservation_across_matrix(self):
        rows = run()["rows"]
        self.assertEqual(len(rows), 1152)
        for row in rows:
            policy = POLICIES[row["policy"]]
            self.assertLessEqual(row["peak_retained"], policy.capacity + policy.retry_capacity)
            self.assertEqual(row["offered"], sum(row[k] for k in
                             ("completed", "refused", "expired", "pending")))
            self.assertEqual(row["pending"], 0)
