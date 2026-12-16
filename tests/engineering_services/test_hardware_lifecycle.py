# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import unittest

from engineering.platform.hardware_lifecycle import DOMAINS, PHYSICAL, evaluate
from engineering.platform.profile_budget import fingerprint


class HardwareLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.old = {"schema": "zarc.hardware-inventory/1", "target": "fixture",
                    "configuration_sha256": "a" * 64,
                    "board": {"manufacturer": "fixture", "part": "board",
                              "revision": "A", "design_sha256": "b" * 64},
                    "components": {"U1": {"manufacturer": "fixture", "part": "mcu",
                        "stepping": "A", "datasheet_sha256": "c" * 64,
                        "errata_catalog_sha256": "d" * 64, "errata": {},
                        "safety_document": {"state": "NOT_APPLICABLE", "document_sha256": None,
                                            "review_sha256": "e" * 64}}}}
        self.new = deepcopy(self.old)
        self.new["components"]["U1"]["stepping"] = "B"

    def review(self):
        report = evaluate(self.old, self.new)["record"]
        return {"schema": "zarc.hardware-change-review/1",
                "change_set_sha256": report["change_set_sha256"],
                "decision": "APPROVED", "reviewer": "fixture-reviewer",
                "review_id": "review-1",
                "changes": {row["id"]: {"impact_sha256": "f" * 64,
                    "regressions": {domain: {"verdict": "PASS",
                        "environment": "PHYSICAL" if domain in PHYSICAL else "HOST",
                        "artifact_sha256": "1" * 64} for domain in DOMAINS}}
                    for row in report["changes"]}}

    def assess(self, review=None):
        result = evaluate(self.old, self.new, review)
        self.assertEqual(result["sha256"], fingerprint(result["record"]))
        self.assertEqual(result["record"]["acceptance"], "NOT RUN")
        self.assertFalse(result["record"]["substitution_authority"])
        return result["record"]

    def test_stepping_changes_and_all_impact_domains(self):
        report = self.assess()
        self.assertEqual(report["status"], "BLOCKED")
        self.assertEqual(report["changes"][0]["kind"], "SILICON_STEPPING")
        self.assertEqual(report["changes"][0]["required_domains"], list(DOMAINS))
        result = self.assess(self.review())
        self.assertEqual(result["status"], "CANDIDATE_REVIEW_COMPLETE")
        self.assertEqual(result["physical_qualification"], "NOT RUN")

    def test_board_substitution_addition_and_configuration(self):
        self.new["board"]["revision"] = "B"
        self.new["configuration_sha256"] = "2" * 64
        self.new["components"]["U1"]["part"] = "replacement"
        self.new["components"]["U2"] = deepcopy(self.old["components"]["U1"])
        result = self.assess()
        self.assertEqual([r["kind"] for r in result["changes"]],
                         ["BOARD_REVISION_OR_DESIGN", "CONFIGURATION", "SUBSTITUTION", "ADDED"])
        self.assertEqual(self.assess(self.review())["status"], "CANDIDATE_REVIEW_COMPLETE")

    def test_removed_component_is_a_change(self):
        self.old["components"]["U2"] = deepcopy(self.old["components"]["U1"])
        self.assertIn("REMOVED", [r["kind"] for r in self.assess()["changes"]])

    def test_new_errata_open_and_missing_catalog_block(self):
        self.new["components"]["U1"]["errata"]["E1"] = {
            "disposition": "AFFECTED_OPEN", "review_sha256": None}
        result = self.assess(self.review())
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("AFFECTED_OPEN", [r["reason"] for r in result["blockers"]])
        self.new["components"]["U1"].update(errata={}, errata_catalog_sha256=None)
        result = self.assess(self.review())
        self.assertIn("ERRATA_CATALOG_UNAVAILABLE", [r["reason"] for r in result["blockers"]])

    def test_unavailable_safety_document_blocks(self):
        self.new["components"]["U1"]["safety_document"] = {
            "state": "UNAVAILABLE", "document_sha256": None, "review_sha256": None}
        self.assertIn("SAFETY_DOCUMENT_UNAVAILABLE",
                      [r["reason"] for r in self.assess(self.review())["blockers"]])

    def test_incomplete_or_simulated_regressions_block(self):
        review = self.review()
        regressions = review["changes"]["component/U1"]["regressions"]
        del regressions["software"]
        regressions["electrical"]["environment"] = "SIL"
        regressions["safety"]["verdict"] = "FAIL"
        reasons = {r["reason"] for r in self.assess(review)["blockers"]}
        self.assertEqual(reasons, {"REGRESSION_MISSING", "PHYSICAL_REGRESSION_REQUIRED", "FAIL"})

    def test_stale_review_and_cross_target_refused(self):
        review = self.review()
        self.new["components"]["U1"]["datasheet_sha256"] = "3" * 64
        with self.assertRaises(ValueError):
            self.assess(review)
        self.new["target"] = "other"
        with self.assertRaises(ValueError):
            self.assess()

    def test_unreviewed_erratum_exclusion_refused(self):
        self.new["components"]["U1"]["errata"]["E1"] = {
            "disposition": "NOT_AFFECTED", "review_sha256": None}
        with self.assertRaises(ValueError):
            self.assess()

    def test_unchanged_inventory_requires_review(self):
        self.new = deepcopy(self.old)
        self.assertEqual(self.assess()["status"], "BLOCKED")
        self.assertEqual(self.assess(self.review())["status"], "CANDIDATE_REVIEW_COMPLETE")

if __name__ == "__main__":
    unittest.main()
