# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.platform.lock_order import check_lock_trace


class LockOrderTests(unittest.TestCase):
    def setUp(self):
        self.locks = [dict(id="a", rank=1, hold_ns=10, block_ns=5, priority_protocol="inheritance"),
                      dict(id="b", rank=2, hold_ns=10, block_ns=5, priority_protocol="ceiling")]

    def event(self, kind, lock, time, actor="task"):
        return dict(actor=actor, kind=kind, lock=lock, time_ns=time)

    def test_valid_nested_trace(self):
        e = self.event
        result = check_lock_trace(self.locks, [e("request","a",0), e("acquire","a",2),
            e("request","b",3), e("acquire","b",4), e("release","b",5), e("release","a",7)])
        self.assertEqual(result["trace_verdict"], "MATCH")
        self.assertEqual(result["locks"]["a"]["max_hold_ns"], 5)
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_order_and_external_wait(self):
        e = self.event
        result = check_lock_trace(self.locks, [e("request","b",0), e("acquire","b",1),
            e("remote_wait",None,2), e("request","a",3), e("acquire","a",4),
            e("io_wait",None,5), e("release","a",6), e("release","b",7)])
        self.assertEqual([x["reason"] for x in result["issues"]],
                         ["EXTERNAL_WAIT_WHILE_HELD", "LOCK_ORDER", "EXTERNAL_WAIT_WHILE_HELD"])

    def test_timing_and_incomplete(self):
        e = self.event
        result = check_lock_trace(self.locks, [e("request","a",0), e("acquire","a",6),
            e("release","a",17), e("request","b",18)])
        self.assertEqual([x["reason"] for x in result["issues"]],
                         ["BLOCK_LIMIT", "HOLD_LIMIT", "INCOMPLETE_TRACE", "UNOBSERVED_LOCK"])

    def test_competing_and_cancel(self):
        e = self.event
        result = check_lock_trace(self.locks, [e("request","a",0), e("acquire","a",1),
            e("request","a",2,"other"), e("acquire","a",3,"other"),
            e("cancel","a",8,"other"), e("release","a",9)])
        self.assertEqual([x["reason"] for x in result["issues"]],
                         ["UNMATCHED_OR_COMPETING_ACQUIRE", "BLOCK_LIMIT", "UNOBSERVED_LOCK"])

    def test_invalid_inputs(self):
        e = self.event
        with self.assertRaises(ValueError):
            check_lock_trace(self.locks, [e("request","a",1), e("acquire","a",0)])
        self.locks[0]["priority_protocol"] = "none"
        with self.assertRaises(ValueError):
            check_lock_trace(self.locks, [e("request","a",0)])

if __name__ == "__main__":
    unittest.main()
