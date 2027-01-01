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

    def test_malformed_snapshot_refused(self):
        for field in ("sources", "observations", "run_id"):
            snapshot=self.fixture()
            del snapshot[field]
            with self.subTest(field=field), self.assertRaises(ValueError):
                project(snapshot,self.anchors())
        for field, value in (("sources", []), ("observations", None), ("run_id", 1)):
            snapshot=self.fixture()
            snapshot[field]=value
            with self.subTest(field=field), self.assertRaises(ValueError):
                project(snapshot,self.anchors())

    def test_invalid_observation_refused(self):
        for field, value in (("source", "unknown"), ("source", []),
                             ("sequence", True), ("arrival_ordinal", -1),
                             ("source_ns", True)):
            snapshot=self.fixture()
            snapshot["observations"][0][field]=value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                project(snapshot,self.anchors())
        snapshot=self.fixture()
        del snapshot["observations"][0]["source_ns"]
        with self.assertRaises(ValueError):
            project(snapshot,self.anchors())

    def test_anchor_boundaries_and_missing_timestamp(self):
        snapshot=self.fixture()
        snapshot["observations"][0]["source_ns"]=10
        snapshot["observations"][1]["source_ns"]=200
        result=project(snapshot,self.anchors())["observations"]
        self.assertEqual([(r["logical_lower_ns"],r["logical_upper_ns"]) for r in result],
                         [(0,2),(96,104)])
        snapshot["observations"][0]["source_ns"]=None
        projection=project(snapshot,self.anchors())
        self.assertEqual([r["source"] for r in projection["observations"]],["b"])
        self.assertEqual(projection["unprojected_observations"],[
            {"source":"a","sequence":0,"arrival_ordinal":0,"source_ns":None,
             "reason":"SOURCE_TIMESTAMP_UNAVAILABLE"}])
        self.assertEqual(projection["observation_counts"],
                         {"input":2,"projected":1,"unprojected":1})

    def test_all_timestamps_unavailable_preserve_every_identity(self):
        snapshot=self.fixture()
        for row in snapshot["observations"]:
            row["source_ns"]=None
        projection=project(snapshot,self.anchors())
        self.assertEqual(projection["observations"],[])
        self.assertEqual([r["source"] for r in projection["unprojected_observations"]],["a","b"])
        self.assertEqual(projection["observation_counts"],
                         {"input":2,"projected":0,"unprojected":2})
        self.assertEqual(projection["physical_synchronization"],"NOT VERIFIED")

    def test_duplicate_identity_or_ordinal_refused_even_when_unprojected(self):
        for duplicate_identity in (True, False):
            snapshot=self.fixture()
            row=snapshot["observations"][1]
            row["source_ns"]=None
            if duplicate_identity:
                row["source"]="a"
                row["sequence"]=0
            else:
                row["arrival_ordinal"]=0
            with self.subTest(duplicate_identity=duplicate_identity), self.assertRaises(ValueError):
                project(snapshot,self.anchors())


if __name__ == "__main__":
    unittest.main()
