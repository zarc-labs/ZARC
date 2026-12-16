# SPDX-License-Identifier: Apache-2.0
import copy
import unittest
from engineering.platform.profiling_comparison import compare_profiling


class ProfilingComparisonTests(unittest.TestCase):
    def setUp(self):
        self.images={"off":"a"*64,"on":"b"*64}
        self.config="c"*64
        self.workload="d"*64
        base=dict(schema="zarc.profiling-observation/1",profile="off",
            image_sha256=self.images["off"],configuration_sha256=self.config,
            workload_sha256=self.workload,method="fixture-1",clock_id="mono-1",
            samples=[dict(id="sample-1",elapsed_ns=10,cpu_ns=8,ram_bytes=32,
                          flash_bytes=128,collection_bytes=0)])
        self.off=base
        self.on=copy.deepcopy(base)
        self.on.update(profile="on",image_sha256=self.images["on"])
        self.on["samples"][0].update(elapsed_ns=12,cpu_ns=9,ram_bytes=40,flash_bytes=160,collection_bytes=4)

    def check(self):
        return compare_profiling(self.off,self.on,expected_workload_sha256=self.workload,
            expected_configuration_sha256=self.config,expected_images=self.images,expected_method="fixture-1")

    def test_matched_deltas_and_bandwidth(self):
        result=self.check()
        row=result["comparisons"][0]["metrics"]
        self.assertEqual(row["elapsed_ns"]["delta"],2)
        self.assertEqual(row["ram_bytes"]["delta"],8)
        self.assertEqual(row["collection_bandwidth_bytes_per_second"]["on"],
                         {"numerator":4000000000,"denominator":12})
        self.assertEqual(result["acceptance"],"NOT RUN")

    def test_incompatible_images_and_configuration(self):
        self.on["image_sha256"]=self.images["off"]
        with self.assertRaises(ValueError): self.check()
        self.on["image_sha256"]=self.images["on"]
        self.on["configuration_sha256"]="e"*64
        with self.assertRaises(ValueError): self.check()

    def test_missing_and_duplicate_samples(self):
        self.on["samples"].append(copy.deepcopy(self.on["samples"][0]))
        with self.assertRaises(ValueError): self.check()
        self.on["samples"].pop()
        self.on["samples"][0]["id"]="other"
        with self.assertRaises(ValueError): self.check()

    def test_wrong_clock_and_workload(self):
        self.on["clock_id"]="mono-2"
        with self.assertRaises(ValueError): self.check()
        self.on["clock_id"]="mono-1"
        self.on["workload_sha256"]="f"*64
        with self.assertRaises(ValueError): self.check()

    def test_invalid_values_and_no_mutation(self):
        before=copy.deepcopy((self.off,self.on))
        self.check()
        self.assertEqual(before,(self.off,self.on))
        for bad in (True,-1,1<<63):
            self.on["samples"][0]["cpu_ns"]=bad
            with self.assertRaises(ValueError): self.check()
        self.on["samples"][0]["cpu_ns"]=9
        self.on["samples"][0]["elapsed_ns"]=0
        with self.assertRaises(ValueError): self.check()

if __name__ == "__main__":
    unittest.main()
