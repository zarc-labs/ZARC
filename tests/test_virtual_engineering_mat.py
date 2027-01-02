# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
from io import BytesIO
import importlib.util
import json
from pathlib import Path
import unittest

from engineering.integration.oaif_schema_bundle import SCHEMA_BYTES
from engineering.local_exchange.virtual_engineering_project import ProjectError
from engineering.local_exchange.virtual_engineering_lab import reference_lab
from engineering.local_exchange.virtual_engineering_mat import export_mat_measurement, import_mat_measurement


@unittest.skipUnless(importlib.util.find_spec("numpy") and importlib.util.find_spec("scipy"),
                     "optional MAT dependencies unavailable")
class MatMeasurementTests(unittest.TestCase):
    def setUp(self):
        self.schemas = {k: json.loads(SCHEMA_BYTES[k]) for k in
                        ("measurement-document", "semantic-library", "timing")}
        self.fixture = json.loads((Path(__file__).parent / "fixtures" / "oaif7" /
                                   "cross-document-series.example.json").read_text(encoding="utf-8"))

    def test_round_trip_both_documents(self):
        for key in ("referenceDocument", "candidateDocument"):
            document = self.fixture[key]
            meta, binary = export_mat_measurement(document, self.schemas)
            self.assertEqual(import_mat_measurement(meta, binary, self.schemas), document)

    def test_standard_mat_reader_independent_column_expectations(self):
        import scipy.io as sio
        bundle = reference_lab("a" * 40, self.schemas)
        doc = bundle["experiments"][1]["document"]
        meta, binary = export_mat_measurement(doc, self.schemas)
        data = sio.loadmat(BytesIO(binary))
        self.assertEqual(data["value_n"].ravel().tolist(), [110, 160, 210])
        self.assertEqual(data["value_d"].ravel().tolist(), [1, 1, 1])
        self.assertEqual(data["canonical_n"].ravel().tolist(), [11, 8, 21])
        self.assertEqual(data["canonical_d"].ravel().tolist(), [10, 5, 10])
        self.assertEqual(data["present"].ravel().tolist(), [1, 1, 1])
        self.assertEqual(import_mat_measurement(meta, binary, self.schemas), doc)

    def test_independent_generated_mat_and_unsigned_boundary(self):
        import numpy as np
        import scipy.io as sio
        doc = deepcopy(self.fixture["referenceDocument"])
        doc["measurements"] = [doc["measurements"][0]]
        row = doc["measurements"][0]
        row.update(value={"numerator": "-9223372036854775808", "denominator": "1"},
                   canonicalValue={"numerator": "-9223372036854775808", "denominator": "1"},
                   absoluteUncertainty={"numerator": "18446744073709551615", "denominator": "1"},
                   canonicalUncertainty={"numerator": "18446744073709551615", "denominator": "1"})
        meta, _ = export_mat_measurement(doc, self.schemas)
        arrays = {"layout_version": [[1]], "present": [[1]]}
        arrays = {k: np.array(v, dtype="uint8") for k, v in arrays.items()}
        for n in ("value_n", "canonical_n"):
            arrays[n] = np.array([[-(2**63)]], dtype="int64")
        for n in ("uncertainty_n", "canonical_unc_n"):
            arrays[n] = np.array([[2**64-1]], dtype="uint64")
        for d in ("value_d", "canonical_d", "uncertainty_d", "canonical_unc_d"):
            arrays[d] = np.array([[1]], dtype="uint64")
        stream = BytesIO()
        sio.savemat(stream, arrays, format="5")
        self.assertEqual(import_mat_measurement(meta, stream.getvalue(), self.schemas), doc)

    def test_refuse_wrong_type_layout_and_missing_sample_numbers(self):
        import numpy as np
        import scipy.io as sio
        meta, binary = export_mat_measurement(self.fixture["referenceDocument"], self.schemas)
        original = sio.loadmat(BytesIO(binary))
        original = {k: v for k, v in original.items() if not k.startswith("__")}
        for field, update in (("value_n", lambda a: a.astype("float64")),
                              ("layout_version", lambda a: np.array([[2]], dtype="uint8")),
                              ("value_d", lambda a: np.ones_like(a))):
            arrays = dict(original)
            arrays[field] = update(arrays[field])
            stream = BytesIO()
            sio.savemat(stream, arrays, format="5")
            with self.assertRaises((ProjectError, ValueError)):
                import_mat_measurement(meta, stream.getvalue(), self.schemas)


if __name__ == "__main__":
    unittest.main()
