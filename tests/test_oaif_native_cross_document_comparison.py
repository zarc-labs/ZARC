# SPDX-License-Identifier: Apache-2.0
"""Explicit cross-document offline comparison of fictional measurement series."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from engineering.integration.oaif_measurement_comparison import compare_cross_document_series
from engineering.integration.oaif_measurement_document import admit_measurement_document
from engineering.integration.oaif_native import ContractValueError
from engineering.integration.oaif_schema_bundle import SCHEMA_BYTES


def ratio(numerator, denominator=1):
    return {"numerator": str(numerator), "denominator": str(denominator)}


class CrossDocumentTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).parent / "fixtures" / "oaif7" / "cross-document-series.example.json"
        self.data = json.loads(path.read_text(encoding="utf-8"))
        self.schemas = {name: json.loads(SCHEMA_BYTES[name])
                        for name in ("measurement-document", "semantic-library", "timing")}
        for key in ("referenceDocument", "candidateDocument"):
            self.assertEqual(admit_measurement_document(self.data[key], self.schemas), "ADMIT")

    def compare(self, data=None):
        data = self.data if data is None else data
        return compare_cross_document_series(
            data["referenceDocument"], data["candidateDocument"], data["referenceIds"],
            data["candidateIds"], data["mapping"], self.schemas)

    def test_explicit_affine_alignment_and_normalization(self):
        before = deepcopy(self.data)
        result = self.compare()
        self.assertEqual(result["alignment"], "caller-declared-affine-nominal-time")
        self.assertEqual(result["mapping"], before["mapping"])
        self.assertEqual(result["referenceCanonicalUnit"], "metre")
        self.assertEqual(result["candidateCanonicalUnit"], "candidateUnit")
        rows = result["rows"]
        self.assertEqual([row["timeNs"] for row in rows],
                         [ratio(-3), ratio(0), ratio(3, 2), ratio(3), ratio(9, 2),
                          ratio(27670116110564327421, 2)])
        zero = rows[1]
        self.assertEqual(zero["candidate"]["localTicks"], "-2")
        self.assertEqual(zero["candidate"]["localTimeNs"], ratio(-1))
        self.assertEqual(zero["candidate"]["canonicalValue"], ratio(2))
        self.assertEqual(zero["candidate"]["comparisonValue"], ratio(11, 10))
        self.assertEqual(zero["candidate"]["comparisonUncertainty"], ratio(1, 20))
        self.assertEqual(zero["candidate"]["comparisonTimingUncertaintyNs"], ratio(6))
        self.assertEqual(zero["delta"], ratio(1, 10))
        self.assertEqual(zero["combinedUncertainty"], ratio(3, 20))
        self.assertTrue(zero["intervalsOverlap"])
        self.assertEqual(rows[-1]["delta"], ratio(1))
        self.assertFalse(rows[-1]["intervalsOverlap"])
        self.assertEqual(rows[2]["reference"]["state"], "UNAVAILABLE")
        self.assertEqual(rows[4]["candidate"]["state"], "UNAVAILABLE")
        self.assertEqual(rows[4]["reference"], {"state": "ABSENT"})
        self.assertIsNone(rows[4]["delta"])
        self.assertEqual(result["counts"], {"rows": 6, "compared": 2, "overlapping": 1,
                         "disjoint": 1, "referenceAbsent": 1, "candidateAbsent": 2,
                         "referenceUnavailable": 1, "candidateUnavailable": 1})
        self.assertEqual(self.data, before)

    def test_explicit_offset_does_not_infer_nearby_matches(self):
        data = deepcopy(self.data)
        data["mapping"]["candidateToReferenceTime"]["offsetNs"] = ratio(31, 10)
        result = self.compare(data)
        self.assertEqual(result["counts"]["compared"], 0)
        self.assertEqual(result["counts"]["rows"], 9)
        self.assertTrue(all(row["delta"] is None for row in result["rows"]))

    def test_missing_or_incompatible_mapping_is_refused(self):
        for mutator, code in (
            (lambda d: d["mapping"].pop("candidateToReferenceTime"), "SERIES_MAPPING"),
            (lambda d: d["mapping"]["candidate"].update(clock="unknown"), "SERIES_MAPPING"),
            (lambda d: d["mapping"]["candidateToReferenceTime"].update(scale=ratio(0)), "SERIES_MAPPING"),
            (lambda d: d["mapping"]["candidateToReferenceValue"].update(scale=ratio(-1)), "SERIES_MAPPING"),
            (lambda d: d["referenceIds"].append("otherFrame"), "SERIES_CONTEXT"),
            (lambda d: d["referenceIds"].append("r0"), "SERIES_DUPLICATE_TICK"),
        ):
            data = deepcopy(self.data)
            mutator(data)
            with self.assertRaises(ContractValueError) as error:
                self.compare(data)
            self.assertEqual(error.exception.code, code)
        data = deepcopy(self.data)
        library = data["candidateDocument"]["semanticLibrary"]
        for item in library["units"] + library["quantities"]:
            item["dimension"] = [0, 0, 1, 0, 0, 0, 0]
        self.assertEqual(admit_measurement_document(data["candidateDocument"], self.schemas), "ADMIT")
        with self.assertRaises(ContractValueError) as error:
            self.compare(data)
        self.assertEqual(error.exception.code, "SERIES_CONTEXT")


    def test_explicit_root_frame_pair_and_axis_mismatch(self):
        data = deepcopy(self.data)
        for side, frame in (("reference", "referenceFrame"), ("candidate", "candidateFrame")):
            document = data[side + "Document"]
            document["semanticLibrary"]["frames"].append(
                {"id": frame, "description": "Fictional root frame", "axes": ["length"]})
            for row in document["measurements"]:
                if row["id"] in data[side + "Ids"]:
                    row["referenceFrame"] = frame
            data["mapping"][side]["referenceFrame"] = frame
        self.assertEqual(self.compare(data)["counts"]["compared"], 2)
        data["candidateDocument"]["semanticLibrary"]["frames"][-1]["axes"] = ["different"]
        self.assertEqual(admit_measurement_document(data["candidateDocument"], self.schemas), "ADMIT")
        with self.assertRaises(ContractValueError) as error:
            self.compare(data)
        self.assertEqual(error.exception.code, "SERIES_CONTEXT")
