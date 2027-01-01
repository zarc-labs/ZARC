# SPDX-License-Identifier: Apache-2.0
"""Focused semantic regression independent of release corpus fixture mutations."""
import unittest
from hashlib import sha256
from engineering.integration.oaif_native import canonical_artifact_bytes
from engineering.integration.oaif_module_set import admit_module_set
from engineering.integration.oaif_engineering_package import admit_engineering_package


class ModulePackageTests(unittest.TestCase):
    def test_module_and_package_identity(self):
        def shape(name):
            return {"$schema": "https://json-schema.org/draft/2020-12/schema",
                    "$id": "urn:test:" + name, "type": "object"}
        schemas = {name: shape(name) for name in ("module-set", "semantic-library", "engineering-package")}
        library = {"library": "sample", "version": "1.0.0", "units": [], "quantities": [], "frames": [], "types": []}
        module = {"id": "module", "version": "1.0.0", "semanticLibrary": library}
        self.assertEqual(admit_module_set(module, schemas), "ADMIT")
        artifact = {"id": module["id"], "version": module["version"], "document": module,
                    "digest": sha256(canonical_artifact_bytes(module)).hexdigest(), "dependsOn": []}
        package = {"id": "org.example.package", "namespace": "org.example", "artifacts": [artifact],
                   "passports": [], "requirements": [], "assessments": [], "evidence": [], "decisions": []}
        self.assertEqual(admit_engineering_package(package, schemas), "ADMIT")
        artifact["dependsOn"].append({key: artifact[key] for key in ("id", "version", "digest")})
        self.assertEqual(admit_engineering_package(package, schemas), "EP_DEPENDENCY_CYCLE")
        artifact["digest"] = "0" * 64
        self.assertEqual(admit_engineering_package(package, schemas), "EP_DIGEST")
