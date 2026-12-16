# SPDX-License-Identifier: Apache-2.0
import unittest
from session import SCENARIO, expected, parse_status, parse_metric


class SessionTests(unittest.TestCase):
    def test_strict_status(self):
        self.assertEqual(parse_status("ZARC-VHL STATUS role=body seq=3 mode=1 request=1 eligible=1 accepted=1"),
                         expected("body", SCENARIO[2]))
        for line in ("", "ZARC-VHL STATUS role=body seq=3 mode=3 request=1 eligible=1 accepted=1",
                     "ZARC-VHL STATUS role=body seq=3 mode=1 request=1 eligible=1 accepted=1 extra"):
            with self.assertRaises(ValueError):
                parse_status(line)

    def test_native_metrics(self):
        record="ZARC-VHL METRIC role=body seq=3 uptime_ms=20 elapsed_cycles=5 stack_free=100"
        self.assertEqual(parse_metric(record,"body",3,19)["stack_free_bytes"],100)
        with self.assertRaises(ValueError):
            parse_metric(record,"body",4,19)
        with self.assertRaises(ValueError):
            parse_metric(record,"body",3,21)
        with self.assertRaises(ValueError):
            parse_metric(record.replace("stack_free=100","stack_free=0"),"body",3,19)

    def test_safety_observer_and_stale_status(self):
        for row in SCENARIO:
            self.assertEqual(expected("safety",row)[4],0)
        # The stale row repeats sequence 8. A refused sample still publishes
        # the request it carried and holds eligibility; the safety observer
        # reports that hold as degraded rather than as a plain hold.
        self.assertEqual(expected("body",SCENARIO[8]),("body",8,0,1,0,0))
        self.assertEqual(expected("safety",SCENARIO[8]),("safety",8,2,1,0,0))
        self.assertEqual(expected("safety",SCENARIO[3]),("safety",4,2,1,0,1))


if __name__ == "__main__":
    unittest.main()
