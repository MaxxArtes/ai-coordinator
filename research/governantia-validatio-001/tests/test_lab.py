import unittest
from experiments import defensive,distributed,flow,governance

class LabTests(unittest.TestCase):
    def test_trace_negative_control_rejects_unreserved_effect(self):
        jobs=governance.fixture(46000,"normal")
        self.assertIn("unauthorized_or_duplicate_effect",governance.audit(
            jobs,"normal",[(0,"effect",0,0)]))

    def test_trace_negative_control_rejects_old_writer_when_activating_revision(self):
        jobs=governance.fixture(46000,"normal")
        allowed=jobs[1]
        trace=[(0,"reserve",allowed.id,allowed.need),(17,"revision",2,0)]
        self.assertIn("revision_fence",governance.audit(jobs,"normal",trace))

    def test_trace_negative_control_rejects_overcommit(self):
        jobs=governance.fixture(46000,"normal")
        self.assertIn("capacity",governance.audit(jobs,"normal",[(0,"reserve",1,13)]))

    def test_unknown_oracle_never_emits_effect_in_window(self):
        r=governance.simulate(46000,"oracle_outage","D")
        self.assertFalse([x for x in r["trace"] if x[1]=="effect" and 9<=x[0]<15])

    def test_grants_and_proofs_cannot_be_replaced_by_text(self):
        self.assertEqual(sum(x["accepted"] for x in defensive.decisions()),1)

    def test_expiring_remote_lease_is_reserved_until_fixture_confirmation(self):
        r=distributed.simulate(46100,8,"adaptive")
        self.assertGreater(r["quarantine_ticks"],0)
        self.assertEqual(r["duplicate"],0)
        self.assertEqual(r["overlapping_leases"],0)

    def test_critical_notifications_preserved_under_burst(self):
        base=flow.run_case(46200,"burst","individual")
        other=flow.run_case(46200,"burst","panel")
        self.assertEqual(base["mandatory"],other["mandatory"])
        self.assertTrue(other["all_delivered"])
        self.assertLess(other["signals"],base["signals"])
