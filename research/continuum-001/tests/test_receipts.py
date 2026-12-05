from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from experiments.receipts import Outbox, Refused, Sink, transaction


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        self.folder=TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.sinkfile=Path(self.folder.name)/"effects.sqlite3"
        self.boxfile=Path(self.folder.name)/"queue.sqlite3"
        self.sink=Sink(self.sinkfile)
        self.box=Outbox(self.boxfile)
        self.sink.authorize_epoch("a",-1,0,True)
        self.box.stage("a","assigned",0,{"work":3})

    def fail_after_commit(self):
        raise TimeoutError("receipt lost after destination commit")

    def test_restart_after_commit_and_lost_ack(self):
        with self.assertRaises(TimeoutError):
            self.box.dispatch("a","assigned",self.sink,self.fail_after_commit)
        reread=Outbox(self.boxfile)
        self.assertEqual(reread.dispatch("a","assigned",Sink(self.sinkfile)),"recovered")
        self.assertEqual(reread.dispatch("a","assigned",self.sink),"already_acknowledged")
        with transaction(self.sinkfile) as con:
            self.assertEqual(con.execute("SELECT count(*) FROM effects").fetchone()[0],1)

    def test_receiver_fences_old_epoch(self):
        with self.assertRaises(Refused):
            self.sink.authorize_epoch("a",0,1,None)
        self.sink.authorize_epoch("a",0,1,True)
        with self.assertRaises(Refused):
            self.box.dispatch("a","assigned",self.sink)

    def test_parallel_replay_fires_once(self):
        with ThreadPoolExecutor(8) as pool:
            statuses=list(pool.map(lambda _:self.box.dispatch("a","assigned",self.sink),range(32)))
        self.assertEqual(statuses.count("committed"),1)
        with transaction(self.sinkfile) as con:
            self.assertEqual(con.execute("SELECT count(*) FROM effects").fetchone()[0],1)

    def test_payload_change_and_scope(self):
        self.sink.deliver("a","k",0,{"v":1})
        with self.assertRaises(Refused):
            self.sink.deliver("a","k",0,{"v":2})
        with self.assertRaises(Refused):
            self.sink.deliver("b","k",0,{"v":1})

    def test_old_receipt_reconciles_after_authority_move(self):
        with self.assertRaises(TimeoutError):
            self.box.dispatch("a","assigned",self.sink,self.fail_after_commit)
        self.sink.authorize_epoch("a",0,1,True)
        self.assertEqual(self.box.dispatch("a","assigned",self.sink),"recovered")
        with self.assertRaises(Refused):
            self.sink.deliver("a","new",0,{"v":1})
