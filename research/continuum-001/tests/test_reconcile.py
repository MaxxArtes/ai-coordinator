from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from experiments.receipts import Outbox, Sink, transaction
from experiments.reconcile import inspect


class ReadOnlyRecoveryTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.outbox, self.sink = Path(tmp.name)/"intent.sqlite", Path(tmp.name)/"sink.sqlite"
        self.box = Outbox(self.outbox)
        self.target = Sink(self.sink)
        self.target.authorize_epoch("blue",-1,0,True)
        self.box.stage("blue","op",0,{"value":2})

    def test_absence_never_dispatches(self):
        self.assertEqual(inspect(self.outbox,self.sink,"blue","op"),("unknown","receipt_missing"))
        with transaction(self.sink) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM effects").fetchone()[0],0)

    def test_confirmed_receipt_survives_old_writer_revocation(self):
        self.target.deliver("blue","op",0,{"value":2})
        self.target.authorize_epoch("blue",0,1,True)
        self.assertEqual(inspect(self.outbox,self.sink,"blue","op"),("pass","receipt_confirmed"))
        with transaction(self.outbox) as db:
            self.assertEqual(db.execute("SELECT state FROM pending").fetchone()[0],"pending")

    def test_conflict_and_storage_loss_are_distinct(self):
        self.target.deliver("blue","op",0,{"value":3})
        self.assertEqual(inspect(self.outbox,self.sink,"blue","op"),("fail","receipt_conflict"))
        self.sink.unlink()
        self.assertEqual(inspect(self.outbox,self.sink,"blue","op"),("unknown","unreadable"))
        self.assertFalse(self.sink.exists())

    def test_wrong_scope_is_not_a_match(self):
        self.target.deliver("blue","op",0,{"value":2})
        self.assertEqual(inspect(self.outbox,self.sink,"red","op"),("unknown","intent_missing"))
