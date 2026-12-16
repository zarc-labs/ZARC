# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import unittest
from engineering.local_exchange.serialization import sha256_object
from engineering.platform.virtual_mobility import digest
from engineering.platform.model_admission import admit_model, evaluate_admitted_model


class ModelAdmissionTests(unittest.TestCase):
    def setUp(self):
        self.model = {"version": "1", "weights": [2, 3], "bias": 1}
        self.manifest = {"schema": "zarc.model-admission/1", "model_id": "linear",
                         "version": "1", "artifact_sha256": digest(self.model),
                         "inputs": [{"name": "input", "shape": [2], "dtype": "float64"}],
                         "outputs": [{"name": "output", "shape": [1], "dtype": "float64"}],
                         "preprocessing": "identity-1", "precision": "float64",
                         "runtime": "reference/1", "operations": ["linear"],
                         "provenance": {"producer": "fixture", "source_sha256": "a"*64,
                                        "training_record_sha256": "b"*64, "license": "MIT"}}

    def run_model(self, manifest, pin=None, model=None):
        return evaluate_admitted_model(self.model if model is None else model, manifest,
                [{"input": [1, 2], "expected": 9}],
                expected_manifest_sha256=pin or sha256_object(manifest),
                runtime="reference/1", preprocessing="identity-1")

    def test_matched_model(self):
        report = self.run_model(self.manifest)
        self.assertEqual(report["evaluation"]["mean_absolute_error"], 0)
        self.assertEqual(report["admission"]["artifact_sha256"], digest(self.model))
        self.assertFalse(report["admission"]["deployment_authority"])

    def test_invalid_contracts(self):
        for key, value in (("inputs", []), ("outputs", []), ("version", "2"),
                           ("artifact_sha256", "c"*64), ("operations", ["unsupported"]),
                           ("precision", "float32"), ("runtime", "other"),
                           ("preprocessing", "other"), ("provenance", {})):
            with self.subTest(key=key):
                manifest = deepcopy(self.manifest)
                manifest[key] = value
                with self.assertRaises(ValueError):
                    self.run_model(manifest)

    def test_schema_aliases_and_unimplemented_preprocessing(self):
        for shape in ([2.0], [True]):
            manifest = deepcopy(self.manifest)
            manifest["inputs"][0]["shape"] = shape
            with self.assertRaises(ValueError):
                self.run_model(manifest)
        manifest = deepcopy(self.manifest)
        manifest["outputs"][0]["shape"] = [True]
        with self.assertRaises(ValueError):
            self.run_model(manifest)
        manifest = dict(self.manifest, preprocessing="unimplemented-1")
        with self.assertRaises(ValueError):
            admit_model(self.model, manifest, expected_manifest_sha256=sha256_object(manifest),
                        runtime="reference/1", preprocessing="unimplemented-1")
        report = self.run_model(self.manifest)
        report["admission"]["inputs"][0]["shape"][0] = 9
        self.assertEqual(self.manifest["inputs"][0]["shape"], [2])

    def test_independent_pin_and_artifact(self):
        with self.assertRaises(ValueError):
            self.run_model(self.manifest, "0"*64)
        with self.assertRaises(ValueError):
            self.run_model(self.manifest, model={"version": "1", "weights": [1], "bias": 0})

if __name__ == "__main__":
    unittest.main()
