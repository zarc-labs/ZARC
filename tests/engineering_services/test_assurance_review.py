# SPDX-License-Identifier: Apache-2.0
"""Synthetic review-input tests, not safety qualification."""
from copy import deepcopy
import hashlib
import unittest

from engineering.services.assurance_review import STAGES, build, fingerprint

REV = "a" * 40
RAW = b"synthetic scoped evidence"
DIGEST = hashlib.sha256(RAW).hexdigest()


class AssuranceReviewTests(unittest.TestCase):
    def setUp(self):
        self.item = dict(id="fixture", owner="owner", due_gate="G4")
        self.config = dict(id="config", tools=[dict(self.item, version="1.0", tool_sha256="b" * 64)],
                           functions=[dict(self.item, kind="perception")], lifecycle_items=[dict(self.item)])
        self.records = [self.record("tool", "assessment", dict(impact="POSSIBLE", detection="SUPPORTED",
                        qualification="REQUIRED", rationale="selected tool assessment", assessment_evidence=DIGEST,
                        validation_result="PASS", validation_evidence=DIGEST)),
                        self.record("function", "assessment", dict(operating_domain="bench only",
                        insufficiencies="limited observations", misuse_applicability="APPLICABLE",
                        misuse_rationale="fixture boundaries", interface_evidence=DIGEST,
                        diagnostic_evidence=DIGEST, unresolved_risks=[]))]
        self.records += [self.record("lifecycle", stage, dict(hazard_analysis="allocated hazard",
                         fault_response="allocated response", evidence=DIGEST, unresolved_risks=[])) for stage in STAGES]

    def record(self, kind, stage, details):
        return dict(kind=kind, id="fixture", stage=stage, source_commit=REV,
                    configuration_sha256=fingerprint(self.config), details=details)

    def evaluate(self, records=None, artifacts=None, config=None, pin=None):
        config = self.config if config is None else config
        return build(config, self.records if records is None else records,
                     {DIGEST: RAW} if artifacts is None else artifacts, source_commit=REV,
                     expected_configuration_sha256=fingerprint(config) if pin is None else pin)

    def test_complete_inventory_never_grants_approval(self):
        report = self.evaluate()
        self.assertEqual(len(report["rows"]), 6)
        self.assertEqual(set(report["summary"].values()), {"REVIEW_REQUIRED"})
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(report["independent_review"], "NOT RUN")
        self.assertFalse(report["authority_granted"])
        self.assertEqual(report, self.evaluate(list(reversed(self.records))))
        self.assertEqual(report["report_sha256"], fingerprint({k: v for k, v in report.items() if k != "report_sha256"}))

    def test_missing_stages_and_empty_selection(self):
        report = self.evaluate(self.records[:-1])
        self.assertEqual(report["summary"]["lifecycle"], "HOLD")
        missing = [r for r in report["rows"] if r["state"] == "MISSING"]
        self.assertEqual([(r["stage"], r["owner"], r["due_gate"]) for r in missing], [("shutdown", "owner", "G4")])
        report = self.evaluate([], {}, dict(id="empty", tools=[], functions=[], lifecycle_items=[]))
        self.assertEqual(set(report["summary"].values()), {"NO_SCOPE_DECLARED"})
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_tool_qualification_and_validation_holds(self):
        for change in (dict(validation_result="FAIL"), dict(validation_result="NOT RUN", validation_evidence=None),
                       dict(qualification="UNDETERMINED"), dict(assessment_evidence=None),
                       dict(detection="NOT_SUPPORTED", qualification="NOT_REQUIRED", validation_result="NOT REQUIRED",
                            validation_evidence=None)):
            records = deepcopy(self.records)
            records[0]["details"].update(change)
            with self.subTest(change=change):
                self.assertEqual(self.evaluate(records)["summary"]["tool"], "HOLD")
        records = deepcopy(self.records)
        records[0]["details"].update(qualification="NOT_REQUIRED", validation_result="NOT REQUIRED", validation_evidence=None)
        self.assertEqual(self.evaluate(records)["summary"]["tool"], "REVIEW_REQUIRED")

    def test_intended_function_and_lifecycle_risks_remain_open(self):
        for index, change, key in ((1, dict(unresolved_risks=["risk-1"]), "function"),
                                   (1, dict(misuse_applicability="UNDETERMINED"), "function"),
                                   (1, dict(diagnostic_evidence=None), "function"),
                                   (2, dict(unresolved_risks=["risk-2"]), "lifecycle"),
                                   (2, dict(evidence=None), "lifecycle")):
            records = deepcopy(self.records)
            records[index]["details"].update(change)
            with self.subTest(change=change):
                self.assertEqual(self.evaluate(records)["summary"][key], "HOLD")

    def test_scope_and_integrity_refusals(self):
        for change in (dict(source_commit="b" * 40), dict(configuration_sha256="b" * 64),
                       dict(id="other"), dict(stage="other"), dict(kind=[])):
            records = deepcopy(self.records)
            records[0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.evaluate(records)
        with self.assertRaises(ValueError):
            self.evaluate(self.records + [self.records[0]])
        with self.assertRaises(ValueError):
            self.evaluate(artifacts={DIGEST: b"tampered"})
        with self.assertRaises(ValueError):
            self.evaluate(artifacts={})
        with self.assertRaises(ValueError):
            self.evaluate(pin="c" * 64)
        with self.assertRaises(ValueError):
            self.evaluate(artifacts={DIGEST: RAW, hashlib.sha256(b"unused").hexdigest(): b"unused"})
        records = deepcopy(self.records)
        records[0]["details"]["validation_evidence"] = None
        with self.assertRaises(ValueError):
            self.evaluate(records)

    def test_duplicate_inventory_invalid_fields_and_detached_report(self):
        config = deepcopy(self.config)
        config["tools"].append(config["tools"][0])
        with self.assertRaises(ValueError):
            self.evaluate(config=config)
        records = deepcopy(self.records)
        records[1]["details"]["unresolved_risks"] = [None]
        with self.assertRaises(ValueError):
            self.evaluate(records)
        report = self.evaluate()
        report["rows"][0]["details"]["operating_domain"] = "edited"
        self.assertNotEqual(report, self.evaluate())
        self.assertEqual(self.records[1]["details"]["operating_domain"], "bench only")


if __name__ == "__main__":
    unittest.main()
