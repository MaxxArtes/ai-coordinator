import unittest

from experiments import cp3_admission as admission,cp3_distribution as distribution
from experiments import cp3_supervision as human


class ContinuityTests(unittest.TestCase):
    def test_missing_predictor_matches_fifo(self):
        groups=[]
        for arm in admission.ARMS:
            result=admission.simulate(46500,"missing",arm)
            admission.verify(46500,"missing",result["trace"])
            groups.append(result["trace"])
        self.assertTrue(all(g==groups[0] for g in groups))

    def test_trace_auditor_rejects_effect_without_grant(self):
        with self.assertRaises(AssertionError):
            admission.verify(46500,"wrong",[(0,"start",0,5)])

    def test_review_gate_preserves_approvals_but_exposes_upstream_queue(self):
        plain=human.simulate(46600,"limited","compute")
        control=human.simulate(46600,"limited","human")
        self.assertEqual(plain["approved"],control["approved"])
        self.assertLess(control["peak_pending_review"],plain["peak_pending_review"])
        self.assertGreater(control["unadmitted_end"],0)

    def test_no_remote_duplicate_in_congestion(self):
        row=distribution.simulate(46800,32,"congested","adaptive")
        self.assertGreater(row["held_ticks"],0)
        self.assertEqual(row["duplicates"],0)
