"""Positive and refusal cases for the candidate topology contract."""
# SPDX-License-Identifier: Apache-2.0
import copy
import json
from pathlib import Path
import unittest

from engineering.simulation.topology import validate_topology

ROOT = Path(__file__).resolve().parents[2]


class TopologyTests(unittest.TestCase):
    def setUp(self):
        folder = ROOT / "simulation" / "vehicle"
        self.topology = json.loads((folder / "topology-reference.json").read_text())
        self.coverage = json.loads((folder / "coverage-matrix.json").read_text())

    def test_exact_native_fixture(self):
        result = validate_topology(self.topology, self.coverage)
        self.assertEqual(result["ecu_count"], 4)
        self.assertEqual(result["configuration_check"], "PASS")
        self.assertEqual(result["execution"], "NOT RUN")
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_unknown_target(self):
        self.topology["ecus"][0]["target"] = "other"
        with self.assertRaises(ValueError):
            validate_topology(self.topology, self.coverage)

    def test_duplicate_role(self):
        self.topology["ecus"][1] = copy.deepcopy(self.topology["ecus"][0])
        with self.assertRaises(ValueError):
            validate_topology(self.topology, self.coverage)

    def test_unallocated_capability(self):
        self.topology["ecus"][0]["capabilities"].append("lin")
        with self.assertRaises(ValueError):
            validate_topology(self.topology, self.coverage)

    def test_missing_capability(self):
        self.topology["ecus"][0]["capabilities"].pop()
        with self.assertRaises(ValueError):
            validate_topology(self.topology, self.coverage)

    def test_missing_bus_member(self):
        self.topology["networks"][0]["members"].pop()
        with self.assertRaises(ValueError):
            validate_topology(self.topology, self.coverage)

    def test_wrong_protocol(self):
        self.topology["networks"][0]["protocol"] = "ethernet"
        with self.assertRaises(ValueError):
            validate_topology(self.topology, self.coverage)

    def test_unknown_field(self):
        self.topology["extra"] = True
        with self.assertRaises(ValueError):
            validate_topology(self.topology, self.coverage)

    def test_coverage_identity_mismatch(self):
        self.coverage["provider"] = "other"
        with self.assertRaises(ValueError):
            validate_topology(self.topology, self.coverage)

    def test_malformed_coverage(self):
        cases = [None, [], {}, dict(self.coverage, capabilities=None),
                 dict(self.coverage, capabilities={}),
                 dict(self.coverage, capabilities=[None]),
                 dict(self.coverage, capabilities=[{}]),
                 dict(self.coverage, capabilities=[{"capability": "canfd"}])]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(ValueError):
                validate_topology(self.topology, case)

    def test_no_mutation(self):
        expected = copy.deepcopy((self.topology, self.coverage))
        validate_topology(self.topology, self.coverage)
        self.assertEqual((self.topology, self.coverage), expected)

if __name__ == "__main__":
    unittest.main()
