import unittest

from experiments.adaptive_verify import evaluate as verify
from experiments.forecast_holdout import guarded
from experiments.prefetch import evaluate as forecast
from experiments.autonomy_runner import fixture, solve


class ControlTests(unittest.TestCase):
    def test_universal_never_promotes_provisional_results(self):
        row = verify(44400,180,"novel","always")
        self.assertEqual(row["wrong"],0)
        self.assertEqual(row["hypotheses"],0)
        self.assertLessEqual(row["work"],row["budget"])

    def test_known_prefix_guard_does_not_prefetch_novel_keys(self):
        baseline = forecast(44800,"novel","off")
        tested = guarded(44800,"novel")
        self.assertEqual(tested["wait_virtual"],baseline["wait_virtual"])
        self.assertEqual(tested["io_units"],baseline["io_units"])

    def test_fallback_is_exact(self):
        values,queries=fixture(44500,24000,"fallback")
        first,_,_,_=solve(values,queries,"A","fallback")
        second,_,_,used=solve(values,queries,"E","fallback")
        self.assertTrue(used)
        self.assertEqual(first,second)
