# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.platform.dataset_evaluation_declaration import declare_dataset, reproduce_held_out


def policy():
    return {"schema": "zarc.dataset-policy/1", "policy_ref": "dataset-policy-1",
            "approved_licenses": ["CC-BY-4.0"], "required_coverage": ["night", "wet-road"]}


def declaration(**overrides):
    row = {"schema": "zarc.dataset-evaluation-declaration/1", "dataset_ref": "dataset-a",
           "producer": "fixture", "license": "CC-BY-4.0", "source_sha256": "a" * 64,
           "rights_record_sha256": "b" * 64, "representative_samples": ["rep-1", "rep-2"],
           "holdout_samples": ["hold-1"], "subgroups": ["night"],
           "operating_conditions": ["wet-road"], "limitations": ["synthetic fixtures only"]}
    row.update(overrides)
    return row


def tolerance(**overrides):
    row = {"schema": "zarc.held-out-tolerance/1", "approval_ref": "tolerance-1",
           "max_mean_absolute_error": 0.5, "max_absolute_error": 0.25}
    row.update(overrides)
    return row


class DatasetEvaluationDeclarationTests(unittest.TestCase):
    def declare(self, row=None, bound=None):
        return declare_dataset(declaration() if row is None else row, policy=policy(),
                               now_ms=1000 if bound is None else bound)

    def reproduce(self, predictions, reference, bound=None):
        return reproduce_held_out(self.declare(), predictions, reference_predictions=reference,
                                  tolerance=tolerance(), now_ms=1000 if bound is None else bound)

    def test_declared_dataset_carries_no_execution_authority(self):
        report = self.declare()
        self.assertEqual(report["state"], "DECLARED")
        self.assertTrue(report["split_disjoint"])
        self.assertEqual(report["holdout_count"], 1)
        self.assertEqual(report["independent_reproduction"], "NOT RUN")
        self.assertFalse(report["dataset_retained"])
        self.assertFalse(report["deployment_authority"])
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_incomplete_declaration_is_held_not_filtered(self):
        cases = (("SPLIT_NOT_DISJOINT", declaration(holdout_samples=["rep-2"])),
                 ("DATASET_RIGHTS_NOT_APPROVED", declaration(license="proprietary")),
                 ("COVERAGE_NOT_DECLARED", declaration(subgroups=[])),
                 ("REQUIRED_COVERAGE_GAP", declaration(operating_conditions=["urban"])),
                 ("LIMITATIONS_NOT_DECLARED", declaration(limitations=[])))
        for expected, row in cases:
            with self.subTest(expected=expected):
                report = self.declare(row)
                self.assertIn(expected, report["declaration_reasons"])
                self.assertEqual(report["state"], "HELD_INCOMPLETE_DATASET_DECLARATION")
        self.assertEqual(self.declare()["declaration_reasons"], [])

    def test_reproduction_blocks_a_failed_criterion(self):
        report = self.reproduce([1.0, 2.0, 3.0], [1.1, 2.0, 3.0])
        self.assertEqual(report["state"], "REPRODUCED")
        self.assertFalse(report["criteria_blocked"])
        self.assertEqual(report["independent_run"], "CALLER_SUPPLIED")
        self.assertEqual(report["execution"], "NOT RUN")
        blocked = self.reproduce([1.0, 2.0, 3.0], [1.0, 2.0, 3.4])
        self.assertEqual(blocked["state"], "NOT_REPRODUCED_OUTSIDE_TOLERANCE")
        self.assertTrue(blocked["criteria_blocked"])
        self.assertLessEqual(blocked["mean_absolute_difference"], 0.5)
        self.assertGreater(blocked["max_absolute_difference"], 0.25)
        self.assertEqual(blocked["subgroup_limitations"], ["night"])
        self.assertFalse(blocked["deployment_authority"])

    def test_reproduction_requires_a_complete_declaration(self):
        held = dict(declaration(), holdout_samples=["rep-1"])
        with self.assertRaises(ValueError):
            reproduce_held_out(self.declare(held), [1.0], reference_predictions=[1.0],
                               tolerance=tolerance(), now_ms=1000)
        with self.assertRaises(ValueError):
            reproduce_held_out({"schema": "other"}, [1.0], reference_predictions=[1.0],
                               tolerance=tolerance(), now_ms=1000)
        with self.assertRaises(ValueError):
            reproduce_held_out(self.declare(), [1.0], reference_predictions=[1.0],
                               tolerance=dict(tolerance(), approval_ref=""), now_ms=1000)
        with self.assertRaises(ValueError):
            reproduce_held_out(self.declare(), [1.0, 2.0], reference_predictions=[1.0],
                               tolerance=tolerance(), now_ms=1000)

    def test_invalid_policy_and_declaration(self):
        for bound in (True, -1, 1.0, "1000"):
            with self.subTest(bound=bound), self.assertRaises(ValueError):
                self.declare(bound=bound)
        for row in (dict(declaration(), schema="other"), dict(declaration(), source_sha256="short"),
                    dict(declaration(), representative_samples=["rep-1", "rep-1"]),
                    dict(declaration(), holdout_samples=[]), dict(declaration(), dataset_ref="")):
            with self.subTest(row=sorted(row)), self.assertRaises(ValueError):
                self.declare(row)
        with self.assertRaises(ValueError):
            declare_dataset(declaration(), policy=dict(policy(), schema="other"), now_ms=1000)


if __name__ == "__main__":
    unittest.main()
