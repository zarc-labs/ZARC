# SPDX-License-Identifier: Apache-2.0
"""Exact offline comparison of fictional measurement series."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from engineering.integration.oaif_measurement_comparison import compare_measurement_series
from engineering.integration.oaif_measurement_document import admit_measurement_document
from engineering.integration.oaif_native import ContractValueError
from engineering.integration.oaif_schema_bundle import SCHEMA_BYTES


def ratio(numerator, denominator=1):
    return {"numerator": str(numerator), "denominator": str(denominator)}


class MeasurementSeriesTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).parent / "fixtures" / "oaif7" / "measurement-series.example.json"
        self.fixture = json.loads(path.read_text(encoding="utf-8"))
        self.document = self.fixture["document"]
        self.schemas = {name: json.loads(SCHEMA_BYTES[name])
                        for name in ("measurement-document", "semantic-library", "timing")}
        self.assertEqual(admit_measurement_document(self.document, self.schemas), "ADMIT")

    def compare(self, reference=None, candidate=None, document=None):
        return compare_measurement_series(
            self.document if document is None else document,
            self.fixture["referenceIds"] if reference is None else reference,
            self.fixture["candidateIds"] if candidate is None else candidate,
            self.schemas)

    def test_exact_alignment_and_missing_status(self):
        before = deepcopy(self.document)
        result = self.compare()
        self.assertEqual(result["alignment"], "same-document-nominal-ticks")
        self.assertEqual(result["quantity"], "sampleLength")
        self.assertEqual(result["canonicalUnit"], "metre")
        self.assertIsNone(result["referenceFrame"])
        self.assertEqual(result["clock"], "logical")
        rows = result["rows"]
        self.assertEqual([row["ticks"] for row in rows],
                         ["-2", "0", "1", "2", "3", "9223372036854775807"])
        self.assertEqual(rows[0]["timeNs"], ratio(-3))
        self.assertEqual(rows[2]["timeNs"], ratio(3, 2))
        self.assertEqual(rows[-1]["timeNs"], ratio(27670116110564327421, 2))
        self.assertEqual(rows[1]["reference"]["canonicalValue"], ratio(1))
        self.assertEqual(rows[1]["candidate"]["canonicalValue"], ratio(11, 10))
        self.assertEqual(rows[1]["delta"], ratio(1, 10))
        self.assertEqual(rows[1]["combinedUncertainty"], ratio(3, 20))
        self.assertTrue(rows[1]["intervalsOverlap"])
        self.assertEqual(rows[1]["reference"]["timingUncertaintyNs"], "2")
        self.assertEqual(rows[-1]["delta"], ratio(1))
        self.assertEqual(rows[-1]["combinedUncertainty"], ratio(1, 5))
        self.assertFalse(rows[-1]["intervalsOverlap"])
        self.assertEqual(rows[2]["reference"]["state"], "UNAVAILABLE")
        self.assertEqual(rows[2]["reference"]["unavailableReason"], "No sample recorded")
        self.assertNotIn("canonicalValue", rows[2]["reference"])
        self.assertEqual(rows[0]["candidate"], {"state": "ABSENT"})
        self.assertEqual(rows[4]["reference"], {"state": "ABSENT"})
        self.assertEqual(rows[4]["candidate"]["state"], "UNAVAILABLE")
        for index in (0, 2, 3, 4):
            self.assertIsNone(rows[index]["delta"])
            self.assertIsNone(rows[index]["combinedUncertainty"])
            self.assertIsNone(rows[index]["intervalsOverlap"])
        self.assertEqual(result["counts"], {"rows": 6, "compared": 2, "overlapping": 1,
                         "disjoint": 1, "referenceAbsent": 1, "candidateAbsent": 2,
                         "referenceUnavailable": 1, "candidateUnavailable": 1})
        self.assertEqual(self.document, before)
        self.assertEqual(self.compare(list(reversed(self.fixture["referenceIds"])),
                                      list(reversed(self.fixture["candidateIds"]))), result)

    def test_empty_side_and_incompatible_selections(self):
        empty = self.compare([], ["c0"])
        self.assertEqual(empty["rows"][0]["reference"], {"state": "ABSENT"})
        self.assertEqual(empty["counts"]["compared"], 0)
        for reference, candidate, code in (
            ([], [], "SERIES_EMPTY"),
            (["r0"], ["missing"], "SERIES_SELECTION"),
            (["r0", "c0"], [], "SERIES_DUPLICATE_TICK"),
            (["r0"], ["otherQuantity"], "SERIES_CONTEXT"),
            (["r0"], ["otherFrame"], "SERIES_CONTEXT"),
            (["r0"], ["otherClock"], "SERIES_CONTEXT"),
        ):
            with self.subTest(reference=reference, candidate=candidate):
                with self.assertRaises(ContractValueError) as error:
                    self.compare(reference, candidate)
                self.assertEqual(error.exception.code, code)
        invalid = deepcopy(self.document)
        invalid["measurements"][0]["canonicalValue"] = ratio(0)
        with self.assertRaises(ContractValueError) as error:
            self.compare(document=invalid)
        self.assertEqual(error.exception.code, "MEAS_CANONICAL_VALUE")


    def test_signed_delta_inclusive_overlap_and_both_unavailable(self):
        swapped = self.compare(["c0"], ["r0"])["rows"][0]
        self.assertEqual(swapped["delta"], ratio(-1, 10))
        self.assertTrue(swapped["intervalsOverlap"])
        boundary = deepcopy(self.document)
        row = next(item for item in boundary["measurements"] if item["id"] == "c0")
        row["value"] = row["canonicalValue"] = ratio(23, 20)
        overlap = self.compare(["r0"], ["c0"], boundary)["rows"][0]
        self.assertEqual(overlap["delta"], overlap["combinedUncertainty"])
        self.assertTrue(overlap["intervalsOverlap"])
        both = self.compare(["rMissing"], ["rMissing"])
        self.assertEqual(both["counts"]["referenceUnavailable"], 1)
        self.assertEqual(both["counts"]["candidateUnavailable"], 1)
        self.assertEqual(both["counts"]["compared"], 0)
        self.assertIsNone(both["rows"][0]["intervalsOverlap"])
