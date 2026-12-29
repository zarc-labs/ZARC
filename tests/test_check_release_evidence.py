# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from engineering.tooling.verification import check_release_evidence
from engineering.tooling.verification.check_release_evidence import ROLES, inspect_evidence


class ReleaseEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.revision = "a" * 40
        self.manifest = dict(schema=1, revision=self.revision, artifacts={})

    def add(self, role, content=b"candidate evidence"):
        name = role + ".txt"
        (self.root / name).write_bytes(content)
        self.manifest["artifacts"][role] = dict(path=name, sha256=hashlib.sha256(content).hexdigest())

    def report(self):
        return inspect_evidence(self.root, self.manifest, self.revision)

    def test_complete_inventory_never_authorizes_release(self):
        for role in ROLES:
            self.add(role)
        result = self.report()
        self.assertEqual(result["inventory"], "MATCH")
        self.assertEqual(result["release"], "HOLD")
        self.assertFalse(result["authority_verified"])
        self.assertFalse(result["acceptance_verified"])

    def test_missing_and_modified(self):
        self.add("scope")
        (self.root / "scope.txt").write_bytes(b"changed")
        result = self.report()
        self.assertEqual(result["inventory"], "HOLD")
        self.assertIn("INVENTORY_INCOMPLETE", result["hold_reasons"])
        self.assertEqual(result["artifacts"][0]["state"], "MISMATCH")
        self.assertEqual(result["artifacts"][1]["state"], "MISSING")

    def test_byte_match_still_requires_the_semantic_role_review(self):
        for role in ROLES:
            self.add(role)
        result = self.report()
        self.assertEqual(result["semantic_release_evidence_review"]["state"], "NOT PERFORMED")
        self.assertTrue(result["semantic_release_evidence_review"]["required"])
        self.assertIn("EVIDENCE_ROLE_SUITABILITY_NOT_ASSESSED", result["hold_reasons"])
        self.assertNotIn("INVENTORY_INCOMPLETE", result["hold_reasons"])
        self.assertTrue(all(row["role_suitability"] == "NOT ASSESSED" for row in result["artifacts"]))
        self.assertEqual(result["release"], "HOLD")

    def test_empty_file_not_evidence(self):
        self.add("scope", b"")
        result = self.report()
        # The bytes do match the recorded digest, so saying MISMATCH reported a difference that
        # was not there. EMPTY is its own state and still does not satisfy the inventory.
        self.assertEqual(result["artifacts"][0]["state"], "EMPTY")
        self.assertEqual(result["artifacts"][0]["bytes"], 0)
        self.assertEqual(result["inventory"], "HOLD")
        self.assertIn("INVENTORY_INCOMPLETE", result["hold_reasons"])

    def test_revision_and_unknown_role(self):
        with self.assertRaises(ValueError):
            inspect_evidence(self.root, self.manifest, "b" * 40)
        self.add("unknown")
        with self.assertRaises(ValueError):
            self.report()

    def test_traversal_and_symlink(self):
        self.add("scope")
        entry = self.manifest["artifacts"]["scope"]
        entry["path"] = "../scope.txt"
        self.assertEqual(self.report()["artifacts"][0]["state"], "UNAVAILABLE")
        alias = self.root / "alias.txt"
        try:
            alias.symlink_to(self.root / "scope.txt")
        except OSError:
            self.skipTest("creating a symbolic link needs a privilege this host does not grant")
        entry["path"] = "alias.txt"
        self.assertEqual(self.report()["artifacts"][0]["state"], "UNAVAILABLE")

    def test_duplicate_keys(self):
        with self.assertRaises(ValueError):
            json.loads('{"schema":1,"schema":1}',
                     object_pairs_hook=check_release_evidence.strict_object)


if __name__ == "__main__":
    unittest.main()
