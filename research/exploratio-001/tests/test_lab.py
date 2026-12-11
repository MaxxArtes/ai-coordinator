import unittest

from experiments.run import evaluate, workload, reference
from prototypes.graphs import Claim, Memory, Receipt


class LabTests(unittest.TestCase):
    def test_stale_receipt(self):
        memory = Memory("proof")
        memory.record(Receipt(1, "before", 3, 12, True))
        memory.accept(Claim(3, "before", 12, 1))
        self.assertEqual(memory.lookup(3, "before"), 12)
        self.assertIsNone(memory.lookup(3, "after"))

    def test_untrusted_note_and_mismatched_claim_ignored(self):
        memory = Memory("proof")
        memory.record(Receipt(1, "v", 3, 12, True))
        memory.record(Receipt(2, "v", 3, 99, False))
        memory.accept(Claim(3, "v", 19, 1))
        memory.accept(Claim(3, "v", 99, 2))
        self.assertIsNone(memory.lookup(3, "v"))

    def test_two_verified_values_require_recalculation(self):
        memory = Memory("proof")
        for operation, value in enumerate((12, 13)):
            memory.record(Receipt(operation, "v", 3, value, True))
            memory.accept(Claim(3, "v", value, operation))
        self.assertIsNone(memory.lookup(3, "v"))
        with self.assertRaises(ValueError):
            memory.record(Receipt(0, "v", 3, 23, True))

    def test_read_only_expected_results(self):
        baseline, updated, _ = workload(44000, 48, "churn")
        before, after = reference(baseline), reference(updated)
        self.assertEqual(len(before), 160)
        self.assertEqual(after[0] - before[0], 15)
        self.assertEqual(after[1], before[1])

    def test_outage_recovers_and_budget_same(self):
        result = evaluate(44000, 48, "outage", 4, "proof", "eager")
        self.assertGreater(result["retries"], 0)
        self.assertEqual((result["correct"], result["wrong"]), (48, 0))
        self.assertLessEqual(result["work"], result["work_budget"])

    def test_novel_proofs_may_reduce_coverage(self):
        result = evaluate(44000, 48, "novel", 4, "proof", "scan")
        self.assertEqual(result["correct"] + result["budget_exhausted"], 48)
        self.assertGreater(result["budget_exhausted"], 0)
