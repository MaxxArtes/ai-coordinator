from dataclasses import replace
import unittest

from experiments.approval_storm import (
    POLICIES, SCENARIOS, Request, evaluate, workload,
)


class ApprovalStormTest(unittest.TestCase):
    def test_never_coalesces_across_identity_boundaries(self):
        a = Request("a", "m", 1, "op")
        requests = [a, a, replace(a, agent="b"), replace(a, mission="n"),
                    replace(a, revision=2), replace(a, operation="different")]
        result = evaluate([requests], "combined")
        self.assertEqual(result["merged"], 1)
        self.assertEqual(result["legitimate_scopes_reviewed"], 5)

    def test_filter_does_not_generate_review(self):
        request = Request("a", "m", 1, "op", True)
        result = evaluate([[request, request]], "combined")
        self.assertEqual(result["filtered"], 2)
        self.assertEqual(result["reviewed"], 0)

    def test_conservation_and_tight_bound(self):
        for seed in range(42000, 42032):
            for scenario in SCENARIOS:
                for policy, (_, limit, _) in POLICIES.items():
                    with self.subTest(seed=seed, scenario=scenario, policy=policy):
                        result = evaluate(workload(seed, scenario), policy)
                        self.assertEqual(result["offered"], sum(result[k] for k in
                                         ("deferred", "filtered", "merged", "reviewed", "pending")))
                        if limit is not None:
                            self.assertLessEqual(result["peak"], limit)
