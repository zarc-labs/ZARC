# SPDX-License-Identifier: Apache-2.0
"""Applicability-decision fixtures: owner-supplied decisions, unresolved scope stays open."""
from copy import deepcopy
import unittest

from engineering.local_exchange.serialization import sha256_object
from engineering.services.applicability_decision import record_decisions

REV = "a" * 40


class ApplicabilityDecisionTests(unittest.TestCase):
    def setUp(self):
        self.scope = {"id": "scope-1", "standard_scope": "selected-standard",
                      "edition": "2026-12", "functions": ["f1", "f2"]}
        self.pin = sha256_object(self.scope)

    def decision(self, function_id, decision, *, rationale="documented rationale",
                 owner="owner-1", review_ref="review-1", evidence="b" * 64):
        return {"function_id": function_id, "decision": decision, "rationale": rationale,
                "owner": owner, "review_ref": review_ref, "evidence_sha256": evidence,
                "source_commit": REV, "configuration_sha256": self.pin}

    def record(self, decisions, scope=None, pin=None):
        scope = self.scope if scope is None else scope
        return record_decisions(scope, decisions, source_commit=REV,
                                expected_configuration_sha256=self.pin if pin is None else pin)

    def test_applicable_and_justified_non_applicable_cases_record(self):
        report = self.record([self.decision("f1", "APPLICABLE"),
                              self.decision("f2", "NON_APPLICABLE_JUSTIFIED",
                                            rationale="justified non-applicability",
                                            evidence=None)])
        self.assertEqual(report["verdict"], "RECORDED")
        self.assertEqual(report["open_count"], 0)
        states = {row["function_id"]: row["state"] for row in report["rows"]}
        self.assertEqual(states, {"f1": "RECORDED", "f2": "JUSTIFIED_NON_APPLICABLE"})
        self.assertEqual(report["standard_scope"], "selected-standard")
        self.assertEqual(report["edition"], "2026-12")
        self.assertEqual(report["independent_review"], "NOT RUN")
        self.assertFalse(report["authority_granted"])
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(report["report_sha256"],
                         sha256_object({k: v for k, v in report.items() if k != "report_sha256"}))

    def test_unresolved_scope_remains_open(self):
        report = self.record([self.decision("f1", "APPLICABLE"),
                              self.decision("f2", "UNRESOLVED", rationale="pending analysis")])
        self.assertEqual(report["verdict"], "HOLD")
        self.assertEqual(report["open_count"], 1)
        self.assertEqual([row["state"] for row in report["rows"]], ["RECORDED", "OPEN"])

    def test_missing_decision_remains_open(self):
        report = self.record([self.decision("f1", "APPLICABLE")])
        self.assertEqual(report["verdict"], "HOLD")
        self.assertEqual(report["open_count"], 1)
        missing = [row for row in report["rows"] if row["state"] == "OPEN"]
        self.assertEqual([(row["function_id"], row["decision"], row["owner"]) for row in missing],
                         [("f2", None, None)])

    def test_applicable_function_requires_retained_work_products(self):
        with self.assertRaises(ValueError):
            self.record([self.decision("f1", "APPLICABLE", evidence=None),
                         self.decision("f2", "NON_APPLICABLE_JUSTIFIED", evidence=None)])

    def test_undocumented_rationale_is_refused(self):
        for rationale in ("", "   ", None, 7, "x" * 4097):
            with self.subTest(rationale=type(rationale)):
                with self.assertRaises(ValueError):
                    self.record([self.decision("f1", "APPLICABLE", rationale=rationale),
                                 self.decision("f2", "NON_APPLICABLE_JUSTIFIED", evidence=None)])

    def test_non_applicability_is_never_inferred_from_tooling_state(self):
        record = self.decision("f1", "NON_APPLICABLE_JUSTIFIED", evidence=None)
        record["ai_tools_disabled"] = True
        with self.assertRaises(ValueError):
            self.record([record, self.decision("f2", "NON_APPLICABLE_JUSTIFIED", evidence=None)])

    def test_scope_and_attribution_refusals(self):
        for change in ({"function_id": "f9"}, {"source_commit": "b" * 40},
                       {"configuration_sha256": "c" * 64}, {"decision": "MAYBE"},
                       {"owner": ""}, {"review_ref": "x" * 129}, {"evidence_sha256": "short"},
                       {"function_id": 7}):
            record = self.decision("f1", "APPLICABLE")
            record.update(change)
            with self.subTest(change=change):
                with self.assertRaises(ValueError):
                    self.record([record, self.decision("f2", "NON_APPLICABLE_JUSTIFIED",
                                                       evidence=None)])
        with self.assertRaises(ValueError):
            self.record([self.decision("f1", "APPLICABLE"), self.decision("f1", "APPLICABLE")])

    def test_configuration_identity_refusals(self):
        with self.assertRaises(ValueError):
            self.record([], pin="c" * 64)
        for scope in (dict(self.scope, id=""), dict(self.scope, standard_scope=""),
                      dict(self.scope, edition=""), dict(self.scope, functions=[]),
                      dict(self.scope, functions=["f1", "f1"]),
                      dict(self.scope, functions=["f1"] * 65),
                      {"id": "scope-1"}):
            with self.subTest(scope=sorted(scope)):
                with self.assertRaises(ValueError):
                    self.record([], scope=scope, pin=sha256_object(scope))

    def test_report_is_detached(self):
        report = self.record([self.decision("f1", "APPLICABLE"),
                              self.decision("f2", "NON_APPLICABLE_JUSTIFIED", evidence=None)])
        report["rows"][0]["state"] = "OPEN"
        report["verdict"] = "HOLD"
        again = self.record([self.decision("f1", "APPLICABLE"),
                             self.decision("f2", "NON_APPLICABLE_JUSTIFIED", evidence=None)])
        self.assertEqual(again["verdict"], "RECORDED")
        self.assertEqual(again["rows"][0]["state"], "RECORDED")


if __name__ == "__main__":
    unittest.main()
