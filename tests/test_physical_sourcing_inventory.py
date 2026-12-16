# SPDX-License-Identifier: Apache-2.0
"""Candidate inventory consistency, not physical or procurement admission."""
import csv
import hashlib
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1] / "docs/research/physical-reference-portfolio"

def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()

class SourcingInventoryTests(unittest.TestCase):
    def test_exact_pins_and_preserved_rows(self):
        record = json.loads((ROOT / "sourcing-reconciliation-candidate.json").read_text())
        for path, digest in record["source_blobs"].items():
            self.assertEqual(git_blob((ROOT / path).read_bytes()), digest)
        with (ROOT / "master-bom.csv").open(newline="", encoding="utf-8") as stream:
            original = list(csv.DictReader(stream))
        self.assertEqual(record["line_count"], len(original))
        self.assertEqual(len(record["lines"]), len(original))
        self.assertEqual(len({r["line_id"] for r in record["lines"]}), len(original))
        with (ROOT / "verification-scenarios.csv").open(newline="", encoding="utf-8") as stream:
            scenarios = list(csv.DictReader(stream))
        for source, row in zip(original, record["lines"]):
            self.assertEqual({k: row[k] for k in source}, source)
            configs = source["candidate_configurations"].split(";")
            expected = [{"scenario_id": s["scenario_id"], "configuration": s["configuration"],
                         "requirement_anchors_shorthand": s["requirement_anchors_shorthand"]}
                        for s in scenarios if "ALL" in configs or s["configuration"] in configs]
            self.assertEqual(row["candidate_scenario_links"], expected)
            self.assertFalse(row["order_authority"])
            self.assertEqual(row["supply_status"], "UNVERIFIED")
            self.assertIsNone(row["confirmed_in_kind_qty"])
            self.assertIsNone(row["approved_funding_eur"])
        self.assertFalse(record["procurement_authority"])
        self.assertEqual(record["physical_acceptance"], "NOT RUN")
        self.assertEqual(record["personal_spend_limit_eur"], 0)

if __name__ == "__main__":
    unittest.main()
