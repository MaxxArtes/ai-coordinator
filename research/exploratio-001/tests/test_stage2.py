import unittest
from experiments.recovery import study
from prototypes.receipt_memory import CacheDecision, Grant, retrieve


class RecoveryTests(unittest.TestCase):
    def test_reconcile_ack_without_redispatch(self):
        for seed in range(44300, 44332):
            direct = study(seed, "lost_ack", "redispatch")
            reused = study(seed, "lost_ack", "reconcile")
            self.assertEqual(direct["delivered"], reused["delivered"])
            self.assertEqual((direct["starts"], reused["starts"]), (2, 1))

    def test_expired_or_cancelled_consumers_do_not_receive(self):
        for fault in ("expired_waiter", "cancel_waiter"):
            result = study(44300, fault, "reconcile")
            self.assertEqual(result["delivered"], result["requested"] - 1)

    def test_unknown_blocks_owner_replacement(self):
        result = study(44300, "unknown_after_start", "reconcile")
        self.assertEqual((result["starts"], result["delivered"], result["unknown_retained"]),
                         (1, 0, 1))

    def test_no_authorized_transfer(self):
        result = study(44300, "no_authorized_successor", "reconcile")
        self.assertEqual((result["starts"], result["delivered"], result["denied_transfers"]),
                         (1, 0, 1))

    def test_identity_boundaries_do_not_share(self):
        for fault in ("near_query", "new_version", "other_project", "other_scope"):
            self.assertEqual(study(44300, fault, "reconcile")["groups"], 2)

    def test_expired_grant_precedes_receipt_lookup(self):
        grant = Grant("executor", "p", "s", "file", 12, True)
        with self.assertRaisesRegex(CacheDecision, "current_reader_unauthorized"):
            retrieve("proof", {}, grant, "executor", "version", 12, "unused")
