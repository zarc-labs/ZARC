# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.local_exchange.studio_run_acquisition import RunAcquisition
from engineering.local_exchange.studio_logical_clock import project


class LogicalClockTests(unittest.TestCase):
    def fixture(self):
        r=RunAcquisition("r",{"a":"device-a","b":"device-b"})
        r.append("a",0,15,{"sample":1})
        r.append("b",0,150,{"sample":2})
        for source in ("a","b"):
            r.complete_source(source)
        r.finish()
        return r.snapshot()

    def anchors(self):
        def pair(start,end):
            return [{"source_ns":start,"logical_ns":0,"uncertainty_ns":2},
                    {"source_ns":end,"logical_ns":100,"uncertainty_ns":4}]
        return {"a":pair(10,20),"b":pair(100,200)}

    def test_interpolation_retains_overlap(self):
        p=project(self.fixture(),self.anchors())
        self.assertEqual([(r["logical_lower_ns"],r["logical_upper_ns"])
                          for r in p["observations"]],[(47,53),(47,53)])
        self.assertEqual(p["cross_clock_order"],"NOT ASSERTED")

    def test_extrapolation_and_missing_source_refused(self):
        anchors=self.anchors()
        anchors["a"][0]["source_ns"]=16
        with self.assertRaises(ValueError):
            project(self.fixture(),anchors)
        del anchors["b"]
        with self.assertRaises(ValueError):
            project(self.fixture(),anchors)

if __name__ == "__main__":
    unittest.main()
