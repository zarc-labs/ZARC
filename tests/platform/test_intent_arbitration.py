# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.platform.intent_arbitration import arbitrate


class IntentArbitrationTests(unittest.TestCase):
    def setUp(self):
        self.policy = {"resource":"lamp", "minimum":0, "maximum":100,
                       "requesters":{"a":2,"b":1,"c":2}}
    def row(self, principal, value, **kw):
        return dict({"principal":principal,"id":"1","resource":"lamp","epoch":3,
                     "value":value,"valid_from":5,"valid_until":10}, **kw)
    def run_batch(self, rows):
        return arbitrate(self.policy, rows, now=10, epoch=3)
    def test_precedence_is_order_independent(self):
        rows = [self.row("a",30), self.row("b",60)]
        result = self.run_batch(rows)
        self.assertEqual(result, self.run_batch(rows[::-1]))
        self.assertEqual(result["desired_value"],30)
        self.assertEqual(result["actual_effect"],"UNKNOWN")
    def test_equal_priority_conflict_and_agreement(self):
        self.assertEqual(self.run_batch([self.row("a",30),self.row("c",31)])["decision"],"CONFLICT")
        result = self.run_batch([self.row("a",30),self.row("c",30)])
        self.assertEqual(result["desired_value"],30)
        self.assertEqual([x["status"] for x in result["results"]],["SELECTED","SELECTED"])
    def test_unauthorized_expired_and_stale(self):
        result = self.run_batch([self.row("x",100),self.row("a",100,valid_until=9),
                                 self.row("b",100,epoch=2),self.row("c",101)])
        self.assertEqual(result["decision"],"NO_ELIGIBLE_INTENT")
        self.assertEqual([x["status"] for x in result["results"]],
                         ["OUTSIDE_VALIDITY","STALE_EPOCH","OUT_OF_RANGE","DENIED"])
    def test_duplicate_and_ambiguous_requester(self):
        row=self.row("a",30)
        for other in (row,self.row("a",40,id="2")):
            with self.assertRaises(ValueError): self.run_batch([row,other])
    def test_malformed_and_empty(self):
        with self.assertRaises(ValueError): self.run_batch([self.row("a",True)])
        self.assertEqual(self.run_batch([])["decision"],"NO_ELIGIBLE_INTENT")

if __name__ == "__main__":
    unittest.main()
