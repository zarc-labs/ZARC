# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import csv
from io import StringIO
import json
from pathlib import Path
import unittest

from engineering.integration.oaif_schema_bundle import SCHEMA_BYTES
from engineering.integration.virtual_engineering_project import ProjectError
from engineering.integration.virtual_engineering_lab import reference_lab
from engineering.integration.virtual_engineering_analysis import (
    COLUMNS, export_flat_measurement, import_flat_measurement, analyze_experiments, assess_reference_cohort,
)


def ratio(n, d=1):
    return {"numerator": str(n), "denominator": str(d)}


class EngineeringAnalysisTests(unittest.TestCase):
    def setUp(self):
        self.schemas = {k: json.loads(SCHEMA_BYTES[k]) for k in
                        ("measurement-document", "semantic-library", "timing")}
        self.fixture = json.loads((Path(__file__).parent / "fixtures" / "oaif7" /
                                   "cross-document-series.example.json").read_text(encoding="utf-8"))

    def test_flat_table_preserves_semantics_and_quoted_text(self):
        for key in ("referenceDocument", "candidateDocument"):
            document = deepcopy(self.fixture[key])
            document["measurements"][0]["source"] = 'Fictional, "quoted"\r\n� specimen'
            meta, table = export_flat_measurement(document, self.schemas)
            self.assertEqual(import_flat_measurement(meta, table, self.schemas), document)
            self.assertEqual(export_flat_measurement(import_flat_measurement(meta, table, self.schemas), self.schemas), (meta, table))

    def test_flat_table_rejects_bad_columns_and_missing_rational(self):
        meta, table = export_flat_measurement(self.fixture["referenceDocument"], self.schemas)
        rows = list(csv.reader(StringIO(table.decode("utf-8"))))
        for column, value, row in (("value.denominator", "", 2),
                                   ("value.numerator", "0", next(i for i, r in enumerate(rows) if len(r) == len(COLUMNS) and r[COLUMNS.index("quality")] == "unavailable"))):
            modified = deepcopy(rows)
            modified[row][COLUMNS.index(column)] = value
            output = StringIO(newline="")
            csv.writer(output).writerows(modified)
            with self.assertRaises(ProjectError):
                import_flat_measurement(meta, output.getvalue().encode("utf-8"), self.schemas)
        with self.assertRaises(ProjectError):
            import_flat_measurement(meta, table.replace(b"flat-measurement-table/1", b"flat-measurement-table/2", 1), self.schemas)

    def test_exact_statistics_and_tolerance_boundary(self):
        bundle = reference_lab("a" * 40, self.schemas)
        left, right = bundle["experiments"][:2]
        mapping = bundle["comparisonRequests"][0]["mapping"]
        args = (bundle["project"], left, right, mapping)
        report = analyze_experiments(*args, ratio(1, 10), self.schemas)
        self.assertEqual(report["statistics"], {
            "paired": 3, "withinTolerance": 3, "outsideTolerance": 0,
            "minDelta": ratio(1, 10), "maxDelta": ratio(1, 10), "meanDelta": ratio(1, 10),
            "meanAbsoluteDelta": ratio(1, 10), "maxAbsoluteDelta": ratio(1, 10)})
        self.assertEqual(analyze_experiments(*args, ratio(9, 100), self.schemas)["statistics"]["outsideTolerance"], 3)
        self.assertEqual(report["qualification"], "NOT RUN")
        with self.assertRaises(ProjectError):
            analyze_experiments(*args, ratio(-1), self.schemas)

    def test_statistics_no_matched_samples(self):
        bundle = reference_lab("a" * 40, self.schemas)
        left, right = bundle["experiments"][:2]
        mapping = deepcopy(bundle["comparisonRequests"][0]["mapping"])
        mapping["candidateToReferenceTime"]["offsetNs"] = ratio(100)
        report = analyze_experiments(bundle["project"], left, right, mapping, ratio(1), self.schemas)
        self.assertEqual(report["statistics"]["paired"], 0)
        self.assertIsNone(report["statistics"]["meanDelta"])
        self.assertEqual(report["counts"]["candidateAbsent"], 3)
        self.assertEqual(report["counts"]["referenceAbsent"], 3)

    def test_reference_cohort_keeps_outcomes_and_exact_tolerance(self):
        bundle = reference_lab("a" * 40, self.schemas)
        left, right = bundle["experiments"][:2]
        mapping = bundle["comparisonRequests"][0]["mapping"]
        repeat = deepcopy(right)
        repeat["id"] = "Repeat"
        failed = deepcopy(right)
        failed.update(id="Failed", outcome="failed", reason="fictional missing result", document=None, selection=[])
        not_run = deepcopy(bundle["experiments"][2])
        candidates = [right, repeat, failed, not_run]
        before = deepcopy(candidates)
        mappings = {right["id"]: mapping, repeat["id"]: mapping}
        report = assess_reference_cohort(bundle["project"], left, candidates, mappings, ratio(1, 10), self.schemas)
        self.assertEqual(report["counts"], {"withinTolerance": 2, "outsideTolerance": 0,
                                           "incompleteComparison": 0, "failed": 1, "notRun": 1})
        self.assertFalse(report["allWithinTolerance"])
        self.assertFalse(report["allFullyPaired"])
        self.assertEqual(report["candidates"][0]["comparison"]["statistics"]["meanDelta"], ratio(1, 10))
        self.assertEqual(report["candidates"][2]["reason"], "fictional missing result")
        self.assertIsNone(report["candidates"][3]["comparison"])
        self.assertEqual(report["qualification"], "NOT RUN")
        self.assertEqual(candidates, before)
        strict = assess_reference_cohort(bundle["project"], left, candidates[:2], mappings, ratio(9, 100), self.schemas)
        self.assertTrue(strict["allFullyPaired"])
        self.assertEqual(strict["counts"]["outsideTolerance"], 2)
        self.assertFalse(strict["allWithinTolerance"])
        equal = assess_reference_cohort(bundle["project"], left, candidates[:2], mappings, ratio(1, 10), self.schemas)
        self.assertTrue(equal["allWithinTolerance"])

    def test_reference_cohort_incomplete_and_invalid_inputs(self):
        bundle = reference_lab("a" * 40, self.schemas)
        left, right = bundle["experiments"][:2]
        mapping = deepcopy(bundle["comparisonRequests"][0]["mapping"])
        mapping["candidateToReferenceTime"]["offsetNs"] = ratio(100)
        args = (bundle["project"], left)
        report = assess_reference_cohort(*args, [right], {right["id"]: mapping}, ratio(1), self.schemas)
        row = report["candidates"][0]
        self.assertEqual(row["status"], "incompleteComparison")
        self.assertIsNone(row["hasOutsideTolerance"])
        self.assertFalse(report["allWithinTolerance"])
        self.assertEqual(row["comparison"]["counts"]["candidateAbsent"], 3)
        partial = deepcopy(right)
        partial["selection"] = partial["selection"][:-1]
        original_mapping = bundle["comparisonRequests"][0]["mapping"]
        report = assess_reference_cohort(*args, [partial], {partial["id"]: original_mapping}, ratio(9, 100), self.schemas)
        row = report["candidates"][0]
        self.assertEqual(row["status"], "incompleteComparison")
        self.assertTrue(row["hasOutsideTolerance"])
        self.assertEqual(row["comparison"]["statistics"]["outsideTolerance"], 2)
        self.assertEqual(row["comparison"]["counts"]["candidateAbsent"], 1)
        for candidates, mappings in (([], {}), ([right, right], {}), ([left], {}), ([right], {})):
            with self.assertRaises(ProjectError):
                assess_reference_cohort(*args, candidates, mappings, ratio(1), self.schemas)
        with self.assertRaises(ProjectError):
            assess_reference_cohort(*args, [right], {right["id"]: mapping}, ratio(-1), self.schemas)


if __name__ == "__main__":
    unittest.main()
