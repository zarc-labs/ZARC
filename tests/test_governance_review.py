# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import unittest
from engineering.tooling.governance.governance_review import parse_date, read_register, unique_object, worklist

RISK = b"| RISK-001 | Risk | M | H | Mitigation | Trigger | Lead | Anchor |\n"
CR = b"| CR-001 | Ambiguity | REQ | Issue | Evidence | Impact | Proposal | Board | Proposed |\n"
REV = "a" * 40
DAY = parse_date("2026-12-06")


def record(key="RISK-001", **patch):
    base, owner = (RISK, "Lead") if key.startswith("RISK") else (CR, "Board")
    return dict(id=key, revision=REV, register_sha256=hashlib.sha256(base).hexdigest(),
                date="2026-12-01", owner_role=owner, evidence_sha256="b" * 64, finding="Pending decision") | patch


class GovernanceReviewTests(unittest.TestCase):
    def run_review(self, records, risks=RISK, changes=CR):
        return worklist(risks, changes, records, REV, DAY)

    def test_missing_is_held(self):
        report = self.run_review([])
        self.assertEqual(report["holds"], 2)
        self.assertTrue(all(row["candidate_issues"] for row in report["records"]))

    def test_current_review_not_approval(self):
        report = self.run_review([record(), record("CR-001")])
        self.assertEqual(report["holds"], 0)
        self.assertFalse(report["acceptance_verified"])
        self.assertTrue(all(not row["authorized_decision_verified"] for row in report["records"]))
        self.assertEqual(report["records"][0]["register_status"], "Proposed")

    def test_changed_expired_or_wrong_role(self):
        for patch in (dict(revision="c" * 40), dict(register_sha256="c" * 64),
                      dict(date="2026-11-06"), dict(owner_role="Other")):
            with self.subTest(patch=patch):
                self.assertEqual(self.run_review([record(**patch), record("CR-001")])["holds"], 1)
        self.assertEqual(self.run_review([record(), record("CR-001")], risks=RISK.replace(b"Risk", b"New risk"))["holds"], 1)

    def test_new_id_has_no_invented_mapping(self):
        report = self.run_review([], risks=RISK.replace(b"001", b"999"))
        self.assertIn("candidate links absent", report["records"][1]["reasons"])
        self.assertEqual(report["records"][1]["candidate_issues"], [])

    def test_refuse_malformed_inputs(self):
        for records in ([record(), record()], [record("CR-999")], [record(date="2027-01-01")],
                        [record(evidence_sha256="bad")], [record(unknown="bad")]):
            with self.subTest(records=records), self.assertRaises(ValueError):
                self.run_review(records)
        with self.assertRaises(ValueError):
            read_register((RISK + RISK).decode(), "RISK")
        with self.assertRaises(ValueError):
            read_register(RISK.decode().replace("| M |", "| X |"), "RISK")
        with self.assertRaises(ValueError):
            json.loads('{"a":1,"a":2}', object_pairs_hook=unique_object)


if __name__ == "__main__":
    unittest.main()
