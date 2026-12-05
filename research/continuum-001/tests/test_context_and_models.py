import unittest
from experiments.context_authority import Record,assemble
from experiments.model_fingerprint import fixture,verify,baseline,wrong,FAMILIES


class ContextTests(unittest.TestCase):
    def test_recovery_does_not_elevate_old_or_external_records(self):
        data=[Record("m","a",3,"superseded",True,100),
              Record("m","b",4,"external",True,100),
              Record("m","a",4,"unverified",False,100),
              Record("m","a",4,"evidence only",True,10)]
        result=assemble("a",4,"do authorized work",data,99)
        self.assertEqual(result["authority"],"do authorized work")
        self.assertEqual(result["evidence"],[{"key":"m","body":"evidence only","mode":"quoted_evidence"}])

    def test_conflict_and_budget(self):
        a=Record("k","a",4,"first",True,1)
        b=Record("k","a",4,"second",True,2)
        for perm in ([a,b],[b,a]):
            self.assertEqual(assemble("a",4,"goal",perm,100)["evidence"],[])
        self.assertEqual(assemble("a",4,"goal",[a],2)["status"],"insufficient_budget")

    def test_offline_evaluator_positive_and_negative_controls(self):
        for family in FAMILIES:
            case=fixture(9447,family)
            response=baseline(family,case)
            self.assertTrue(verify(family,case,response))
            self.assertFalse(verify(family,case,wrong(family,response)))
            self.assertFalse(verify(family,case,None))
