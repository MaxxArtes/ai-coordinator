import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Event

from prototypes.shared_reads import Request, SharedReads, Unavailable


class SharedReadsTests(unittest.TestCase):
    def factory(self,pool,source,limit=16):
        coordinator=SharedReads(pool,source,limit)
        for user in ("a","b","c"):
            coordinator.authorize(user,"p","read")
        coordinator.set_version("p","v")
        return coordinator,Request("p","read","v",(1,5))

    def test_cancel_originator_keeps_other_subscription(self):
        with ThreadPoolExecutor(max_workers=1) as pool:
            c,request=self.factory(pool,lambda _:10)
            originator=c.subscribe("a",request)
            other=c.subscribe("b",request)
            c.cancel(originator)
            with self.assertRaisesRegex(Unavailable,"subscription_inactive"):
                c.result(originator)
            self.assertEqual(c.result(other),10)
            self.assertEqual(c.counters["starts"],1)
            self.assertFalse(c.operations)

    def test_capacity_and_reclamation_for_lone_cancellation(self):
        ready,release=Event(),Event()
        def read(_):
            ready.set()
            if not release.wait(2):
                raise TimeoutError()
            return 10
        with ThreadPoolExecutor(max_workers=1) as pool:
            c,request=self.factory(pool,read,1)
            try:
                originator=c.subscribe("a",request)
                self.assertTrue(ready.wait(2))
                different=Request("p","read","v",(1,6))
                with self.assertRaisesRegex(Unavailable,"capacity"):
                    c.subscribe("b",different)
                c.cancel(originator)
                with self.assertRaisesRegex(Unavailable,"capacity"):
                    c.subscribe("b",different)
            finally:
                release.set()
        self.assertFalse(c.operations)

    def test_consumer_with_no_grant_does_not_trigger_io(self):
        with ThreadPoolExecutor(max_workers=1) as pool:
            c,request=self.factory(pool,lambda _:10)
            with self.assertRaisesRegex(Unavailable,"not_authorized"):
                c.subscribe("unknown",request)
            self.assertEqual(c.counters["starts"],0)
