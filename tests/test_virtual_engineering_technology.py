# SPDX-License-Identifier: Apache-2.0
import json
import unittest

from engineering.local_exchange.virtual_engineering_technology import technology_coverage, export_technology_coverage


class TechnologyCoverageTests(unittest.TestCase):
    def test_inventory_and_explicit_external_status(self):
        report = technology_coverage()
        platforms = [e for e in report["entries"] if e["group"] == "platform"]
        artifacts = [e for e in report["entries"] if e["group"] == "artifact"]
        self.assertEqual(len(platforms), 16)
        self.assertEqual(len(artifacts), 23)
        self.assertEqual(len({e["id"] for e in report["entries"]}), 39)
        self.assertTrue(all(e["independentQualification"] == "NOT RUN" and e["nextEvidence"] for e in report["entries"]))
        self.assertEqual({e["id"] for e in platforms if e["evidenceLevel"] == "external"}, {"qnx", "commercial-hypervisors"})
        self.assertEqual(report["productionQualification"], "NOT RUN")

    def test_round_trip_catalogue_and_unknown_version(self):
        data = export_technology_coverage()
        report = json.loads(data)
        self.assertEqual(report, technology_coverage())
        self.assertEqual(data, export_technology_coverage())
        by_id = {e["id"]: e for e in report["entries"]}
        self.assertIsNone(by_id["aaos"]["version"])
        self.assertEqual(by_id["openlabel"]["version"], "1.0.0")
        self.assertEqual(by_id["opendrive"]["version"], "1.8.1")
        self.assertEqual(by_id["parquet"]["evidenceLevel"], "not-established")


if __name__ == "__main__":
    unittest.main()
