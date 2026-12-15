# SPDX-License-Identifier: Apache-2.0
import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from engineering.local_exchange.serialization import sha256_object
from engineering.platform.local_build_identity import collect_built_identity
from tests.platform import test_configuration_identity


class LocalBuildIdentityTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.paths = {}
        for key in ("configuration", "image", "service", "extra"):
            path = self.root / key
            path.write_bytes(key.encode())
            self.paths[key] = path
        self.manifest = dict(schema="zarc.local-build-inventory/1", controller="ecu",
                             origin="source-built", organization="org-2", scope="lab",
                             components=["service"])
        self.pin = sha256_object(self.manifest)

    def collect(self, **overrides):
        args = dict(expected_manifest_sha256=self.pin,
                    configuration_path=self.paths["configuration"], image_path=self.paths["image"],
                    component_paths={"service": self.paths["service"]},
                    captured_ms=950, uncertainty_ms=5)
        return collect_built_identity(self.manifest, **{**args, **overrides})

    def test_hash_actual_artifact_bytes(self):
        record = self.collect()
        self.assertEqual(record["stage"], "built")
        for key in ("configuration", "image"):
            self.assertEqual(record[key+"_sha256"], hashlib.sha256(key.encode()).hexdigest())
        self.assertEqual(record["components"]["service"], hashlib.sha256(b"service").hexdigest())
        self.paths["image"].write_bytes(b"changed")
        self.assertNotEqual(self.collect()["image_sha256"], record["image_sha256"])

    def test_inaccessible_and_extra_components(self):
        record = self.collect(image_path=self.root/"missing", component_paths={"extra":self.paths["extra"]})
        self.assertIsNone(record["image_sha256"])
        self.assertIsNone(record["components"]["service"])
        self.assertEqual(record["components"]["extra"], hashlib.sha256(b"extra").hexdigest())

    def test_reconciler_uses_actual_build_identity(self):
        fixture = test_configuration_identity.ConfigurationIdentityTests("test_exact_five_stage_match_preserves_distinct_sources")
        fixture.setUp()
        record = self.collect()
        built = fixture.plan["controllers"][0]["stages"]["built"]
        for key in ("configuration_sha256", "image_sha256", "components"):
            built[key] = record[key]
        fixture.evidence["records"][2] = record
        self.assertEqual(fixture.check()["result"], "MATCH")
        self.paths["image"].write_bytes(b"wrong-image")
        fixture.evidence["records"][2] = self.collect()
        self.assertEqual(fixture.check()["result"], "HOLD")
        self.assertIn("IDENTITY_MISMATCH", {r["code"] for r in fixture.check()["findings"]})

    def test_pin_and_duplicate_inventory_refusal(self):
        with self.assertRaises(ValueError):
            self.collect(expected_manifest_sha256="0"*64)
        self.manifest["components"].append("service")
        with self.assertRaises(ValueError):
            self.collect(expected_manifest_sha256=sha256_object(self.manifest))

if __name__ == "__main__":
    unittest.main()
