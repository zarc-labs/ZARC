# SPDX-License-Identifier: Apache-2.0
"""Historical content pins can be re-encoded only when reproduced."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from engineering.tooling.pipeline.reconcile_assessment_identities import reconcile, reproduce, unique


class AssessmentIdentityTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

        def git(*args):
            return subprocess.check_output(["git", *args], cwd=self.root).decode().strip()

        git("init", "-q")
        git("config", "user.name", "Fixture")
        git("config", "user.email", "fixture@example.invalid")
        git("config", "core.autocrlf", "false")
        (self.root / "source.txt").write_bytes(b"alpha\n")
        git("add", "source.txt")
        git("commit", "-qm", "reviewed content")
        self.base = git("rev-parse", "HEAD")
        self.blob = git("rev-parse", "HEAD:source.txt")
        (self.root / "source.txt").write_bytes(b"later\n")
        git("commit", "-qam", "changed content")
        self.record = {"requirement_id": "R1", "reviewed_base": self.base,
                       "allocation_review_base": self.base, "finding": "retain this finding",
                       "reviewed_files": {"source.txt": hashlib.sha256(b"alpha\n").hexdigest()}}
        self.payload = {"schema": "zarc.implementation-assessments/2", "records": [self.record]}

    def test_exact_content_reproduced_at_original_commit_not_current(self):
        original = deepcopy(self.payload)
        candidate, report = reconcile(self.root, self.payload)
        self.assertEqual(self.payload, original)
        expected = deepcopy(original)
        expected["records"][0]["reviewed_files"]["source.txt"] = self.blob
        self.assertEqual(candidate, expected)
        self.assertEqual(report["pin_states"], {"EXACT_BYTES": 1})
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_crlf_text_variant_and_wrong_digest(self):
        self.record["reviewed_files"]["source.txt"] = hashlib.sha256(b"alpha\r\n").hexdigest()
        candidate, report = reconcile(self.root, self.payload)
        self.assertIsNotNone(candidate)
        self.assertEqual(report["pin_states"], {"CRLF_TEXT_BYTES": 1})
        self.record["reviewed_files"]["source.txt"] = "0" * 64
        candidate, report = reconcile(self.root, self.payload)
        self.assertIsNone(candidate)
        self.assertEqual(report["unresolved"][0]["state"], "NOT_REPRODUCED")
        self.assertIsNone(reproduce(hashlib.sha256(b"a\0\r\nb").hexdigest(), b"a\0\nb"))

    def test_missing_file_wrong_blob_and_duplicate_record_refused(self):
        self.record["reviewed_files"]["source.txt"] = "f" * 40
        candidate, report = reconcile(self.root, self.payload)
        self.assertIsNone(candidate)
        self.assertEqual(report["unresolved"][0]["state"], "BLOB_IDENTITY_MISMATCH")
        self.record["reviewed_files"] = {"absent.txt": "f" * 40}
        self.assertEqual(reconcile(self.root, self.payload)[1]["unresolved"][0]["state"], "ABSENT_AT_REVIEWED_BASE")
        self.payload["records"].append(deepcopy(self.record))
        with self.assertRaisesRegex(ValueError, "duplicate assessment"):
            reconcile(self.root, self.payload)

    def test_duplicate_json_fields_refused(self):
        with self.assertRaisesRegex(ValueError, "duplicate JSON field"):
            json.loads('{"schema": 1, "schema": 2}', object_pairs_hook=unique)


if __name__ == "__main__":
    unittest.main()
