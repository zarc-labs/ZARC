# SPDX-License-Identifier: Apache-2.0
"""Production AI configuration fixtures: online learning is excluded from admission."""
from copy import deepcopy
import unittest

from engineering.local_exchange.serialization import sha256_object
from engineering.platform.model_admission import admit_model
from engineering.platform.production_ai_configuration import resolve_production
from engineering.platform.virtual_mobility import digest


class ProductionAIConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.model = {"version": "1", "weights": [2, 3], "bias": 1}
        self.manifest = {"schema": "zarc.model-admission/1", "model_id": "linear",
                         "version": "1", "artifact_sha256": digest(self.model),
                         "inputs": [{"name": "input", "shape": [2], "dtype": "float64"}],
                         "outputs": [{"name": "output", "shape": [1], "dtype": "float64"}],
                         "preprocessing": "identity-1", "precision": "float64",
                         "runtime": "reference/1", "operations": ["linear"],
                         "provenance": {"producer": "fixture", "source_sha256": "a" * 64,
                                        "training_record_sha256": "b" * 64, "license": "MIT"}}
        self.admission = admit_model(self.model, self.manifest,
                                     expected_manifest_sha256=sha256_object(self.manifest),
                                     runtime="reference/1", preprocessing="identity-1")
        self.configuration = {
            "schema": "zarc.production-ai-configuration/1",
            "configuration_id": "prod-line-1",
            "runtime": "reference/1",
            "preprocessing": "identity-1",
            "model_manifest_sha256": sha256_object(self.manifest),
            "approved_revision_ref": "rev-0001",
            "online_learning": "DISABLED",
            "admission_sha256": sha256_object(self.admission),
        }

    def resolve(self, configuration=None, admission=None):
        return resolve_production(self.configuration if configuration is None else configuration,
                                  admission=self.admission if admission is None else admission)

    def test_resolved_configuration_records_excluded_online_learning(self):
        result = self.resolve()
        self.assertEqual(result["online_learning"], "DISABLED")
        self.assertTrue(result["online_learning_excluded"])
        self.assertEqual(result["admission"], "MATCHED_DECLARED_CONTRACT")
        self.assertFalse(result["deployment_authority"])
        self.assertEqual(result["configuration_id"], "prod-line-1")
        self.assertEqual(result["approved_revision_ref"], "rev-0001")
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_online_learning_declaration_is_refused(self):
        for value in ("ENABLED", "UNAPPROVED", "disabled", "", True, None, 0):
            configuration = dict(self.configuration, online_learning=value)
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    self.resolve(configuration=configuration)
        configuration = deepcopy(self.configuration)
        del configuration["online_learning"]
        with self.assertRaises(ValueError):
            self.resolve(configuration=configuration)

    def test_unadmitted_runtime_or_preprocessing_is_refused(self):
        for change in (dict(runtime="other"), dict(preprocessing="other"),
                       dict(runtime="PyTorch/2.13.0+cpu")):
            configuration = dict(self.configuration, **change)
            with self.subTest(change=change):
                with self.assertRaises(ValueError):
                    self.resolve(configuration=configuration)

    def test_admission_binding_is_enforced(self):
        for change in (dict(manifest_sha256="c" * 64), dict(admission="REFUSED"),
                       dict(deployment_authority=True), dict(runtime="other")):
            admission = deepcopy(self.admission)
            admission.update(change)
            with self.subTest(change=change):
                with self.assertRaises(ValueError):
                    self.resolve(admission=admission)
        with self.assertRaises(ValueError):
            self.resolve(admission={"manifest_sha256": "c" * 64})
        configuration = dict(self.configuration, admission_sha256="0" * 64)
        with self.assertRaises(ValueError):
            self.resolve(configuration=configuration)

    def test_invalid_identifiers_and_digests_are_refused(self):
        for change in (dict(configuration_id=""), dict(configuration_id="x" * 81),
                       dict(approved_revision_ref=""), dict(model_manifest_sha256="z" * 64),
                       dict(admission_sha256="short"), dict(schema="other")):
            configuration = dict(self.configuration, **change)
            with self.subTest(change=change):
                with self.assertRaises(ValueError):
                    self.resolve(configuration=configuration)

    def test_report_is_detached(self):
        result = self.resolve()
        result["online_learning"] = "ENABLED"
        result["online_learning_excluded"] = False
        again = self.resolve()
        self.assertEqual(again["online_learning"], "DISABLED")
        self.assertTrue(again["online_learning_excluded"])


if __name__ == "__main__":
    unittest.main()
