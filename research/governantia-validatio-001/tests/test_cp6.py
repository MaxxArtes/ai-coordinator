"""Local defensive tests for receipt accounting and simulated fencing."""
import unittest

from experiments.cp6_distribution import audit, simulate
from experiments.cp6_token_ledger import normalize, summarize


ANTHROPIC = dict(input_tokens=10, cache_read_input_tokens=800,
                 cache_creation_input_tokens=50, output_tokens=90)
OPENAI = dict(input_tokens=860, input_tokens_details={"cached_tokens": 800},
              output_tokens=90, output_tokens_details={"reasoning_tokens": 30}, total_tokens=950)


class TokenTests(unittest.TestCase):
    def test_provider_subtotals_have_same_meaning(self):
        self.assertEqual(normalize("anthropic-messages", ANTHROPIC).total, 950)
        self.assertEqual(normalize("openai-responses", OPENAI).total, 950)

    def test_reasoning_included_in_output(self):
        usage = normalize("openai-responses", OPENAI)
        self.assertEqual(usage.reasoning, 30)
        self.assertEqual(usage.output, 90)

    def test_incomplete_anthropic_cache_fields_remain_unknown(self):
        usage = normalize("anthropic-messages", dict(input_tokens=40, output_tokens=20))
        self.assertIsNone(usage.total)

    def test_no_double_bill_missing_requests_remain_unknown(self):
        a = ("lab", "anthropic-messages", "fixture-v1", "1")
        b = ("lab", "anthropic-messages", "fixture-v1", "2")
        keys = ("campaign", "provider", "model", "response_id")
        row = {**dict(zip(keys, a)), "usage": ANTHROPIC}
        result = summarize([row, row], expected={a, b})
        self.assertEqual(result["observed_subtotal"], 950)
        self.assertEqual(result["received"], 1)
        self.assertIsNone(result["campaign_total"])

    def test_conflicting_receipt_is_rejected(self):
        key = ("lab", "anthropic-messages", "fixture-v1", "1")
        row = dict(zip(("campaign", "provider", "model", "response_id"), key), usage=ANTHROPIC)
        conflicting = dict(row, usage=dict(ANTHROPIC, output_tokens=91))
        with self.assertRaises(ValueError):
            summarize([row, conflicting], expected={key})

    def test_impossible_provider_total_is_rejected(self):
        with self.assertRaises(ValueError):
            normalize("openai-responses", dict(OPENAI, total_tokens=951))


class DistributedTraceTests(unittest.TestCase):
    def test_rejects_publication_from_an_old_attempt(self):
        _, trace = simulate(48500, 8, "capacity_shock", "dynamic")
        self.assertTrue(any(event[1] == "rejected" for event in trace))
        changed = [(tick, "published" if state == "rejected" else state, key, attempt, worker)
                   for tick, state, key, attempt, worker in trace]
        with self.assertRaises((AssertionError, KeyError)):
            audit(changed, 8)


if __name__ == "__main__":
    unittest.main()
