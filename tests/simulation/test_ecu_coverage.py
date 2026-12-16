"""Fixture coverage is per instance, not inherited from the board matrix."""
# SPDX-License-Identifier: Apache-2.0
import copy
import unittest
from pathlib import Path

from engineering.local_exchange.serialization import load_json
from engineering.simulation.ecu_coverage import CATALOG, SCENARIO, matrix
from engineering.simulation.provider import ROLES, VARIANTS

ROOT = Path(__file__).resolve().parents[2]


class EcuCoverageTests(unittest.TestCase):
    def setUp(self):
        self.catalog = load_json(ROOT / CATALOG)
        self.scenario = load_json(ROOT / SCENARIO)

    def test_inventory_is_complete_for_fixture_only(self):
        report = matrix(self.catalog, self.scenario, "a" * 40)
        self.assertEqual(report["row_count"], 4*2*24)
        self.assertEqual(report["observed_fixture_rows"], 0)
        self.assertEqual(report["product_ecu_catalog"], "NOT APPROVED")
        self.assertTrue(all(row["acceptance"] == "NOT RUN" for row in report["rows"]))

    def test_only_selected_instance_rows_receive_artifact_pins(self):
        evidence = {"schema": "zarc.vehicle-presentation/1", "source_commit": "a" * 40,
                    "scenario": "DEMO-LIGHT-001", "integrity": "PASS", "environment": "SIL",
                    "acceptance": "NOT RUN", "manifest_sha256": "b" * 64,
                    "variants": {variant: {"elfs": {role: "c" * 64 for role in ROLES},
                        "runs": {run: {role: {"sha256": "d" * 64} for role in ROLES}
                                 for run in ("first", "second")}} for variant in VARIANTS}}
        report = matrix(self.catalog, self.scenario, "a" * 40, evidence)
        self.assertEqual(report["observed_fixture_rows"], report["selected_fixture_rows"])
        self.assertEqual(report["observed_fixture_rows"], 40)
        adc = [row for row in report["rows"] if row["capability"] == "adc"]
        self.assertTrue(all(row["elf_sha256"] is None and row["capture_sha256"] == [] for row in adc))
        self.assertTrue(all(row["board_reference_cases"] for row in adc))
        evidence["source_commit"] = "e" * 40
        with self.assertRaises(ValueError):
            matrix(self.catalog, self.scenario, "a" * 40, evidence)

    def test_changed_role_or_duplicate_capability_refused(self):
        scenario = copy.deepcopy(self.scenario)
        scenario["roles"].append("new")
        with self.assertRaises(ValueError):
            matrix(self.catalog, scenario, "a" * 40)
        catalog = copy.deepcopy(self.catalog)
        catalog["capabilities"].append(catalog["capabilities"][0])
        with self.assertRaises(ValueError):
            matrix(catalog, self.scenario, "a" * 40)


if __name__ == "__main__":
    unittest.main()
