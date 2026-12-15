# SPDX-License-Identifier: Apache-2.0
"""Scoped evidence reuse remains conservative and never grants acceptance."""
import copy
import unittest

from engineering.local_exchange.evidence_validity import assess_scoped_dependency_change


class ScopedEvidenceValidityTests(unittest.TestCase):
    def setUp(self):
        self.baseline = {"configuration_sha256": "a" * 64, "dependencies": {
            "implementation.body": {"kind": "implementation", "semantic_sha256": "b" * 64},
            "timing.body": {"kind": "timing", "semantic_sha256": "c" * 64}}}
        self.checks = [{"check_id": "BODY", "dependencies": ["implementation.body", "timing.body"],
                        "mandatory": True, "source_result": "PASS",
                        "source_configuration_sha256": "a" * 64,
                        "source_evidence_sha256": "d" * 64}]
        declaration = {"configuration_sha256": "a" * 64, "workload_sha256": "e" * 64,
                       "method_id": "timing", "method_version": "1.0",
                       "assumptions": ["fixed workload"],
                       "validity_boundaries": {"clock": "fixture clock"},
                       "invalidation_triggers": ["implementation.body", "timing.body"]}
        self.scopes = {"BODY": {"owner": "Platform Owner",
                                "source": dict(copy.deepcopy(declaration), evidence_sha256="d" * 64),
                                "requested": copy.deepcopy(declaration)}}

    def evaluate(self, active=None):
        return assess_scoped_dependency_change(self.baseline, active or self.baseline,
                                               self.checks, self.scopes)

    def test_exact_scope_is_candidate_only(self):
        report = self.evaluate()
        row = report["checks"][0]
        self.assertEqual(row["scope_review"]["state"], "COMPATIBLE_DECLARATIONS")
        self.assertEqual(row["state"], "CANDIDATE_UNCHANGED")
        self.assertEqual(report["required_execution"], ["BODY"])
        self.assertFalse(report["reuse_authorized"])
        self.assertFalse(row["reuse_authorized"])
        self.assertFalse(report["reduction_allowed"])
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_missing_fields_report_owner(self):
        for field in tuple(self.scopes["BODY"]["source"]):
            with self.subTest(field=field):
                original = self.scopes["BODY"]["source"].pop(field)
                try:
                    row = self.evaluate()["checks"][0]
                    self.assertEqual(row["state"], "HELD")
                    self.assertIn({"field": "source." + field, "reason": "MISSING",
                                   "owner": "Platform Owner"}, row["scope_review"]["issues"])
                finally:
                    self.scopes["BODY"]["source"][field] = original

    def test_incompatible_scope_requires_recheck(self):
        changes = {"workload_sha256": "f" * 64, "method_id": "other",
                   "method_version": "2", "assumptions": ["new workload"],
                   "validity_boundaries": {"clock": "different"}}
        for field, value in changes.items():
            with self.subTest(field=field):
                original = self.scopes["BODY"]["requested"][field]
                self.scopes["BODY"]["requested"][field] = value
                try:
                    report = self.evaluate()
                    self.assertEqual(report["proposed_recheck"], ["BODY"])
                    self.assertIn({"field": "requested." + field, "reason": "INCOMPATIBLE",
                                   "owner": "Platform Owner"},
                                  report["checks"][0]["scope_review"]["issues"])
                finally:
                    self.scopes["BODY"]["requested"][field] = original

    def test_incomplete_trigger_or_wrong_evidence_is_held(self):
        self.scopes["BODY"]["requested"]["invalidation_triggers"] = ["timing.body"]
        self.scopes["BODY"]["source"]["evidence_sha256"] = "f" * 64
        row = self.evaluate()["checks"][0]
        self.assertEqual(row["state"], "HELD")
        self.assertEqual({i["field"] for i in row["scope_review"]["issues"]},
                         {"requested.invalidation_triggers", "source.evidence_sha256"})

    def test_missing_scope_or_owner_does_not_grant_reuse(self):
        self.scopes.clear()
        row = self.evaluate()["checks"][0]
        self.assertEqual(row["scope_review"]["owner"], "UNASSIGNED")
        self.assertEqual(row["state"], "HELD")
        self.scopes["UNKNOWN"] = {}
        with self.assertRaisesRegex(ValueError, "unknown scope"):
            self.evaluate()

    def test_dependency_changes_and_failed_source_are_preserved(self):
        active = copy.deepcopy(self.baseline)
        active["dependencies"]["timing.body"]["semantic_sha256"] = "f" * 64
        self.assertEqual(self.evaluate(active)["checks"][0]["state"], "INVALIDATED")
        self.checks[0]["source_result"] = "FAIL"
        row = self.evaluate()["checks"][0]
        self.assertEqual(row["state"], "HELD")
        self.assertEqual(row["source_result"], "FAIL")


if __name__ == "__main__":
    unittest.main()
