# SPDX-License-Identifier: Apache-2.0
"""Check owner decision trace completeness without granting technical approval."""
import json
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1] / "docs/architecture/5.0.0"


class OwnerDecisionTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / "owner-decisions.json").read_text(encoding="utf-8"))

    def test_decisions_are_unique_and_confirmed(self):
        rows = self.data["decisions"]
        self.assertEqual(self.data["schema"], "zarc.owner-decisions/1")
        self.assertEqual([row["id"] for row in rows],
                         [f"ZARC-DEC-{n:03}" for n in range(1, 31)])
        self.assertTrue(all(row["status"] == "CONFIRMED" and row["decision"].strip()
                            for row in rows))
        self.assertRegex(self.data["basis_commit"], r"^[0-9a-f]{40}$")

    def test_every_registered_change_request_adr_and_risk_is_linked(self):
        allowed = {row["id"] for row in self.data["decisions"]}
        cases = (
            ("change_request_reconciliation", "24-change-requests.md", r"^\| (CR-\d{3}) \|"),
            ("architecture_decision_reconciliation", "adr/README.md", r"^\| \[(ADR-\d{4})\]"),
            ("risk_reconciliation", "23-risks.md", r"^\| (RISK-\d{3}) \|"),
        )
        for field, path, pattern in cases:
            with self.subTest(field=field):
                expected = re.findall(pattern, (ROOT / path).read_text(encoding="utf-8"), re.M)
                rows = self.data[field]
                actual = [row["id"] for row in rows]
                self.assertTrue(expected)
                self.assertEqual(len(expected), len(set(expected)))
                self.assertEqual(len(actual), len(set(actual)))
                self.assertEqual(set(actual), set(expected))
                for row in rows:
                    self.assertTrue(row["owner_decisions"])
                    self.assertEqual(len(row["owner_decisions"]), len(set(row["owner_decisions"])))
                    self.assertLessEqual(set(row["owner_decisions"]), allowed)

    def test_unresolved_change_requests_keep_exit_evidence(self):
        for row in self.data["change_request_reconciliation"]:
            self.assertTrue(row["direction"].strip())
            self.assertTrue(row["remaining"].strip())


if __name__ == "__main__":
    unittest.main()
