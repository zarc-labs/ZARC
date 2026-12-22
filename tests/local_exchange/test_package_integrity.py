"""Isolated correspondence tests using synthetic package metadata."""
# SPDX-License-Identifier: Apache-2.0
import copy
import unittest

from engineering.local_exchange.package_integrity import check_correspondence


def fixture():
    declaration = {"declaration_id": "CD-TEST", "level": "C0",
                   "configuration_id": "CFG-TEST", "requirement_set": "requirements-v3.0.0",
                   "evidence_ids": [], "verdicts": []}
    manifest = {"schema_registry": [{"schema_id": "schema-a", "sha256": "a" * 64},
                                    {"schema_id": "schema-b", "sha256": "b" * 64}],
                "artifacts": [{"artifact_id": "ART-CONFORMANCE", "path": "artifacts/conformance.json",
                               "role": "conformance"},
                              {"artifact_id": "ART-RESULT", "path": "artifacts/result.json",
                               "role": "validation"}],
                "evidence": [{"evidence_id": "EVD-TEST", "artifact_id": "ART-RESULT", "claimed": False}],
                "configuration_id": "CFG-TEST", "requirement_set": "requirements-v3.0.0",
                "conformance": {"declaration_id": "CD-TEST", "level": "C0",
                                "declaration_artifact": "artifacts/conformance.json",
                                "evidence_ids": [], "verdicts": []}}
    return manifest, [("schema-a", "a" * 64), ("schema-b", "b" * 64)], declaration


class PackageIntegrityTests(unittest.TestCase):
    def codes(self, args):
        return {row["code"] for row in check_correspondence(*args)}

    def test_exact_correspondence_and_order_independence(self):
        args = fixture()
        before = copy.deepcopy(args)
        self.assertEqual(check_correspondence(*args), [])
        self.assertEqual(args, before)
        args[1].reverse()
        self.assertEqual(check_correspondence(*args), [])

    def test_schema_identity_digest_correspondence(self):
        args = fixture()
        args[1][0], args[1][1] = ("schema-a", "b" * 64), ("schema-b", "a" * 64)
        self.assertIn("SCHEMA_CORRESPONDENCE", self.codes(args))

    def test_duplicate_registry_id(self):
        args = fixture()
        args[0]["schema_registry"].append(copy.deepcopy(args[0]["schema_registry"][0]))
        self.assertIn("SCHEMA_ID_DUPLICATE", self.codes(args))

    def test_duplicate_or_invalid_schema_artifact_id(self):
        args = fixture()
        args[1].append(args[1][0])
        args[1].append((None, "c" * 64))
        self.assertIn("SCHEMA_ARTIFACT_DUPLICATE", self.codes(args))
        self.assertIn("SCHEMA_ID_INVALID", self.codes(args))

    def test_missing_and_unregistered_schema_artifacts(self):
        args = fixture()
        args[1].pop()
        self.assertIn("SCHEMA_CORRESPONDENCE", self.codes(args))
        args[1].append(("other", "b" * 64))
        self.assertIn("SCHEMA_CORRESPONDENCE", self.codes(args))

    def test_evidence_identity_and_package_item_binding(self):
        args = fixture()
        args[0]["evidence"].append({"evidence_id": "EVD-TEST", "artifact_id": "absent", "claimed": False})
        self.assertIn("EVIDENCE_ID_DUPLICATE", self.codes(args))
        self.assertIn("EVIDENCE_SOURCE_UNRESOLVED", self.codes(args))

    def test_conformance_artifact_binding(self):
        args = fixture()
        args[0]["conformance"]["declaration_artifact"] = "artifacts/result.json"
        self.assertIn("DECLARATION_ARTIFACT_UNRESOLVED", self.codes(args))
        self.assertIn("DECLARATION_UNAVAILABLE", self.codes((args[0], args[1], None)))

    def test_conformance_scope_correspondence(self):
        for field in ("configuration_id", "requirement_set", "level", "declaration_id", "evidence_ids", "verdicts"):
            with self.subTest(field=field):
                args = fixture()
                args[2][field] = "different"
                self.assertIn("DECLARATION_CORRESPONDENCE", self.codes(args))

if __name__ == "__main__":
    unittest.main()
