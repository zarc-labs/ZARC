# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.services.data_subject_inventory import assess_inventory

DAY_MS = 86_400_000


def policy():
    return {"schema": "zarc.data-inventory-policy/1", "policy_ref": "inventory-policy-1",
            "approved_purposes": ["diagnostics"], "approved_jurisdictions": ["DE"],
            "retention_rules": [{"data_class": "runtime-observations", "minimum_days": 1,
                                 "maximum_days": 7, "retention_days": 3,
                                 "approval_ref": "fixture-only"}],
            "max_entries": 8}


def entry(**overrides):
    row = {"entry_ref": "entry-1", "subject_ref": "subject-1", "purpose": "diagnostics",
           "accountable_owner": "owner-1", "data_class": "runtime-observations",
           "jurisdiction": "DE", "retention_start_ms": 0, "active": False,
           "required_evidence": False, "legal_hold": False, "disposal_path": "DELETION",
           "raw_value_sha256": "c" * 64}
    row.update(overrides)
    return row


class DataSubjectInventoryTests(unittest.TestCase):
    def assess(self, entries=None, bound=None, bound_policy=None):
        return assess_inventory([entry()] if entries is None else entries,
                                policy=policy() if bound_policy is None else bound_policy,
                                now_ms=9 * DAY_MS if bound is None else bound)

    def test_expiry_is_reported_without_mutation_authority(self):
        held = entry(entry_ref="entry-2", subject_ref="subject-2", disposal_path="RETAIN_WITH_HOLD",
                     legal_hold=True)
        report = self.assess([entry(), held])
        by_ref = {row["entry_ref"]: row for row in report["entries"]}
        self.assertEqual(by_ref["entry-1"]["decision"], "DISPOSAL_CANDIDATE")
        self.assertEqual(by_ref["entry-1"]["expiry_reason"], "EXPIRED")
        self.assertEqual(by_ref["entry-2"]["decision"], "INCLUDED")
        self.assertEqual(by_ref["entry-2"]["expiry_reason"], "LEGAL_HOLD")
        self.assertEqual(report["disposal_candidates"], 1)
        self.assertFalse(report["deletion_authority"])
        self.assertFalse(report["anonymization_authority"])
        self.assertFalse(report["external_transfer_authority"])
        self.assertFalse(report["host_export_authority"])
        self.assertFalse(report["raw_values_retained"])
        self.assertEqual(report["owner_approval"], "NOT SUPPLIED")
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_unexpired_records_are_included(self):
        report = self.assess(bound=2 * DAY_MS)
        self.assertEqual(report["entries"][0]["decision"], "INCLUDED")
        self.assertEqual(report["entries"][0]["expiry_reason"], "NOT_EXPIRED")
        self.assertEqual(report["excluded_count"], 0)

    def test_out_of_scope_entries_are_excluded_not_filtered(self):
        cases = (("PURPOSE_NOT_APPROVED", entry(purpose="marketing")),
                 ("JURISDICTION_NOT_REVIEWED", entry(jurisdiction="US")),
                 ("DATA_CLASS_UNCLASSIFIED", entry(data_class="raw-personal")),
                 ("DISPOSAL_PATH_UNEARNED", entry(disposal_path="RETAIN_WITH_HOLD")))
        for expected, row in cases:
            with self.subTest(expected=expected):
                report = self.assess([row], bound=2 * DAY_MS)
                self.assertIn(expected, report["entries"][0]["exclusion_reasons"])
                self.assertEqual(report["entries"][0]["decision"], "EXCLUDED")
                self.assertIsNone(report["entries"][0]["expiry_decision"])

    def test_raw_personal_value_is_refused(self):
        with self.assertRaises(ValueError):
            self.assess([dict(entry(), raw_value="someone@example.invalid")])
        with self.assertRaises(ValueError):
            self.assess([dict(entry(), entry_ref="entry-1", subject_ref="subject-1",
                              raw_value_sha256="C" * 64)])

    def test_invalid_policy_and_bounds(self):
        with self.assertRaises(ValueError):
            self.assess([entry(), entry(entry_ref="entry-2")], bound_policy=dict(policy(), max_entries=1))
        with self.assertRaises(ValueError):
            self.assess([entry(), entry()])
        with self.assertRaises(ValueError):
            self.assess([entry(retention_start_ms=10 * DAY_MS)])
        with self.assertRaises(ValueError):
            self.assess([entry(active=1)])
        with self.assertRaises(ValueError):
            self.assess([])

    def test_missing_class_rule_retains_instead_of_disposing(self):
        report = self.assess(bound_policy=dict(policy(), retention_rules=[]), bound=9 * DAY_MS)
        self.assertEqual(report["entries"][0]["expiry_reason"], "POLICY_UNAVAILABLE")
        self.assertEqual(report["entries"][0]["decision"], "INCLUDED")
        self.assertEqual(report["disposal_candidates"], 0)


if __name__ == "__main__":
    unittest.main()
