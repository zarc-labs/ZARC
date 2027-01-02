# SPDX-License-Identifier: Apache-2.0
import importlib.util
import json
import unittest
from unittest.mock import patch

from engineering.integration.oaif_schema_bundle import SCHEMA_BYTES
from engineering.local_exchange.serialization import sha256_bytes
from engineering.integration.virtual_engineering_exchange_campaign import run_reference_exchange_campaign


class ReferenceExchangeCampaignTests(unittest.TestCase):
    def setUp(self):
        self.schemas = {k: json.loads(SCHEMA_BYTES[k]) for k in
                        ("measurement-document", "semantic-library", "timing")}

    def protobuf_available(self):
        try:
            return importlib.util.find_spec("google.protobuf") is not None
        except ModuleNotFoundError:
            return False

    def test_actual_reference_exchange_and_manifest(self):
        report, artifacts = run_reference_exchange_campaign("a" * 40, self.schemas)
        expected_mat = bool(importlib.util.find_spec("numpy") and importlib.util.find_spec("scipy"))
        missing = int(not expected_mat) + int(not self.protobuf_available())
        self.assertEqual(report["counts"], {"PASS": 22 - missing, "FAIL": 0, "NOT RUN": missing})
        from engineering.integration.virtual_engineering_openscenario_metadata import import_openscenario_catalog_metadata
        licence = import_openscenario_catalog_metadata(artifacts["sample.license.catalog.xosc"])
        self.assertEqual(licence["header"]["license"]["text"], "First\rSecond")
        provenance = json.loads(artifacts["sample.buildhistory-comparison.json"])
        self.assertTrue(provenance["sourceFamilyChanged"])
        libraries = json.loads(artifacts["specimen.vss-versioned-libraries.json"])
        self.assertEqual(set(libraries), {"mm", "cm", "km"})
        self.assertEqual(len({library["library"] for library in libraries.values()}), 3)
        cohort = json.loads(artifacts["reference-cohort.json"])
        self.assertEqual(cohort["counts"]["notRun"], 8)
        self.assertFalse(cohort["allWithinTolerance"])
        self.assertEqual(cohort["qualification"], "NOT RUN")
        ssd = json.loads(artifacts["specimen.ssd-description.json"])
        self.assertEqual(ssd["system"]["elements"][0]["elements"][0]["name"], "Label")
        self.assertEqual(ssd["execution"], "NOT RUN")
        mapping = json.loads(artifacts["specimen.ssm-preview.json"])
        self.assertEqual(mapping["rows"][0]["exactRational"], {"numerator": "11", "denominator": "4"})
        self.assertEqual(mapping["binding"], "NOT RUN")
        manifest = [item for row in report["results"] for item in row["artifacts"]]
        self.assertEqual({item["name"] for item in manifest}, set(artifacts))
        self.assertEqual(len(manifest), len(artifacts))
        for item in manifest:
            data = artifacts[item["name"]]
            self.assertEqual(item["sha256"], sha256_bytes(data))
            self.assertEqual(item["bytes"], len(data))
        self.assertEqual(report["externalQualification"], "NOT RUN")
        self.assertEqual(report["consolidatedHostedVerification"], "NOT ASSESSED")

    def test_failed_comparison_and_optional_dependency_are_not_passes(self):
        module = "engineering.integration.virtual_engineering_exchange_campaign"
        original = importlib.util.find_spec
        def dependency(name):
            return None if name == "scipy" else original(name)
        with patch(module + ".import_flat_measurement", return_value={}), \
             patch(module + ".importlib.util.find_spec", side_effect=dependency):
            report, artifacts = run_reference_exchange_campaign("a" * 40, self.schemas)
        by_id = {row["id"]: row for row in report["results"]}
        self.assertEqual(by_id["flat"]["status"], "FAIL")
        self.assertEqual(by_id["mat"]["status"], "NOT RUN")
        missing = int(not self.protobuf_available())
        self.assertEqual(report["counts"], {"PASS": 20 - missing, "FAIL": 1, "NOT RUN": 1 + missing})
        self.assertFalse(any(".flat" in name or name.endswith(".mat") for name in artifacts))


if __name__ == "__main__":
    unittest.main()
