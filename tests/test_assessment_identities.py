"""Assessment identities must be re-encoded only where the recorded digest is reproduced."""
# SPDX-License-Identifier: MIT
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import engineering.tooling.pipeline.reconcile_assessment_identities

REVISION = "a" * 40
CONTENT = b"alpha\n"
BLOB = hashlib.sha1(b"blob %d\0" % len(CONTENT) + CONTENT).hexdigest()


def record(pins, **overrides):
    item = {"requirement_id": "R1", "requirement": "text", "acceptance_criteria": "criterion",
            "disposition": "PARTIAL", "finding": "finding",
            "review_method": "AI-assisted revision-bound source and test inspection",
            "reviewed_base": REVISION, "candidate_link": None, "reviewed_files": pins,
            "reviewed_allocation": {}, "allocation_review_base": REVISION}
    item.update(overrides)
    return item


def payload(*records):
    return {"schema": "zarc.implementation-assessments/2", "records": list(records)}


class IdentityRuleTests(unittest.TestCase):
    def test_recorded_depth_is_classified_once_from_the_recorded_method(self):
        for method, depth in (
                ("Evidence adequacy review — fixture", "EVIDENCE_GAP_ONLY"),
                ("Targeted tracked-source and evidence discovery; fixture", "DISCOVERY_ONLY"),
                ("AI-assisted revision-bound inspection", "SOURCE_INSPECTION_ONLY"),
                ("Independent technical review recorded", "TECHNICAL_REVIEW_RECORDED")):
            with self.subTest(method=method):
                self.assertEqual(tool.classify_depth(method), depth)
        with self.assertRaisesRegex(ValueError, "missing review method"):
            tool.classify_depth("  ")

    def test_a_digest_is_reproduced_by_the_blob_or_its_text_mode_checkout(self):
        self.assertEqual(tool.reproduced(hashlib.sha256(CONTENT).hexdigest(), CONTENT), "BLOB_CONTENT")
        self.assertEqual(tool.reproduced(hashlib.sha256(b"alpha\r\n").hexdigest(), CONTENT),
                         "BLOB_CONTENT_TEXT_MODE")
        self.assertIsNone(tool.reproduced(hashlib.sha256(b"other").hexdigest(), CONTENT))
        self.assertIsNone(tool.reproduced(hashlib.sha256(CONTENT).hexdigest(), None))
        # Binary content has no text-mode variant, so only the exact digest counts.
        self.assertIsNone(tool.reproduced(hashlib.sha256(b"a\r\nb").hexdigest(), b"a\0\nb"))

    def test_duplicate_json_fields_are_refused(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "data.json"
        path.write_text('{"schema": 1, "schema": 2}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "duplicate JSON field"):
            tool.load_json(path)


class MigrationTests(unittest.TestCase):
    def trees(self, content=CONTENT, extra=None):
        tree = {"source.txt": BLOB} if content is not None else {}
        tree.update(extra or {})
        return {REVISION: tree}

    def test_identity_is_reencoded_without_touching_any_other_field(self):
        original = record({"source.txt": hashlib.sha256(CONTENT).hexdigest()})
        data = payload(original)
        migrated, summary = tool.reconcile(
            Path("."), data, lambda revision, path: CONTENT, self.trees())
        self.assertEqual(summary["pin_states"], {"BLOB_CONTENT": 1})
        self.assertEqual(summary["unreconciled"], [])
        self.assertEqual(summary["review_depth_counts"], {"SOURCE_INSPECTION_ONLY": 1})
        migrated_record = migrated["records"][0]
        self.assertEqual(migrated["schema"], tool.SCHEMA)
        self.assertEqual(migrated_record["reviewed_files"], {"source.txt": BLOB})
        self.assertEqual(list(migrated_record)[:8],
                         ["requirement_id", "requirement", "acceptance_criteria", "disposition",
                          "finding", "review_method", "review_depth", "reviewed_base"])
        for key in ("requirement", "acceptance_criteria", "disposition", "finding",
                    "review_method", "reviewed_base", "allocation_review_base"):
            self.assertEqual(migrated_record[key], original[key])

    def test_a_digest_that_is_not_reproduced_is_refused_and_kept(self):
        digest = hashlib.sha256(b"absent content").hexdigest()
        data = payload(record({"source.txt": digest}))
        migrated, summary = tool.reconcile(Path("."), data, lambda revision, path: CONTENT, self.trees())
        self.assertEqual(summary["pin_states"], {"NOT_REPRODUCED": 1})
        self.assertEqual(summary["unreconciled"],
                         [{"requirement_id": "R1", "path": "source.txt", "state": "NOT_REPRODUCED"}])
        self.assertEqual(migrated["records"][0]["reviewed_files"]["source.txt"], digest)

    def test_a_path_absent_from_the_reviewed_revision_is_refused(self):
        data = payload(record({"removed.txt": hashlib.sha256(CONTENT).hexdigest()}))
        _, summary = tool.reconcile(Path("."), data, lambda revision, path: CONTENT, self.trees())
        self.assertEqual(summary["pin_states"], {"ABSENT_AT_REVIEWED_BASE": 1})
        self.assertEqual(len(summary["unreconciled"]), 1)

    def test_a_blob_identity_of_another_content_is_a_mismatch(self):
        data = payload(record({"source.txt": "f" * 40}))
        _, summary = tool.reconcile(Path("."), data, lambda revision, path: CONTENT, self.trees())
        self.assertEqual(summary["pin_states"], {"BLOB_IDENTITY_MISMATCH": 1})
        self.assertEqual(len(summary["unreconciled"]), 1)

    def test_duplicate_assessment_identities_are_refused(self):
        data = payload(record({"source.txt": BLOB}), record({"source.txt": BLOB}))
        with self.assertRaisesRegex(ValueError, "duplicate assessment identity"):
            tool.reconcile(Path("."), data, lambda revision, path: CONTENT)

    def test_unknown_review_revision_is_refused(self):
        data = payload(record({"source.txt": BLOB}, reviewed_base="0" * 40,
                              allocation_review_base="0" * 40))
        with self.assertRaisesRegex(ValueError, "does not name a commit"):
            tool.reconcile(Path("."), data, lambda revision, path: None)


class RepositoryMigrationTests(unittest.TestCase):
    """The tool runs against a real repository history, not a supplied tree."""

    def setUp(self):
        # Git objects are read-only on Windows, so a plain rmtree would fail.
        self.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.git("init", "--quiet")
        (self.root / "source.txt").write_bytes(CONTENT)
        self.write_assessments({"schema": "zarc.implementation-assessments/2", "records": []})
        self.git("add", ".")
        self.commit("baseline")
        self.base = self.git("rev-parse", "HEAD").strip()
        self.write_assessments(payload(record(
            {"source.txt": hashlib.sha256(CONTENT).hexdigest()}, reviewed_base=self.base,
            allocation_review_base=self.base)))
        self.git("add", ".")
        self.commit("assessment")

    def git(self, *args):
        return subprocess.run(["git", "-c", "commit.gpgsign=false", "-c", "user.email=test@example.invalid",
                               "-c", "user.name=Test", *args], cwd=self.root, capture_output=True,
                              text=True, check=True).stdout

    def commit(self, message):
        self.git("commit", "--quiet", "-m", message)

    def write_assessments(self, data):
        (self.root / tool.ASSESSMENTS_REL).parent.mkdir(parents=True, exist_ok=True)
        (self.root / tool.ASSESSMENTS_REL).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    def run_main(self, argv):
        original = tool.REPO_ROOT
        tool.REPO_ROOT = self.root
        self.addCleanup(setattr, tool, "REPO_ROOT", original)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = tool.main(argv)
        return code, out.getvalue() + err.getvalue()

    def test_dry_run_never_writes_the_register_and_apply_is_idempotent(self):
        before = (self.root / tool.ASSESSMENTS_REL).read_bytes()
        code, output = self.run_main(["--out", "build/r1"])
        self.assertEqual(code, 0)
        self.assertIn("Dry run", output)
        self.assertEqual((self.root / tool.ASSESSMENTS_REL).read_bytes(), before)
        self.assertEqual(json.loads((self.root / "build/r1/identity-reconciliation-report.json")
                                    .read_text(encoding="utf-8"))["controlled_writes"], [])
        code, output = self.run_main(["--out", "build/r2", "--apply"])
        self.assertEqual(code, 0)
        self.assertIn("Applied", output)
        applied = json.loads((self.root / tool.ASSESSMENTS_REL).read_text(encoding="utf-8"))
        self.assertEqual(applied["schema"], tool.SCHEMA)
        self.assertEqual(applied["records"][0]["reviewed_files"], {"source.txt": BLOB})
        self.assertEqual(applied["records"][0]["review_depth"], "SOURCE_INSPECTION_ONLY")
        # Re-running the reconciliation reproduces the same document.
        payload_again = tool.load_json(self.root / tool.ASSESSMENTS_REL)
        reader = tool.BlobReader(self.root)
        try:
            migrated, summary = tool.reconcile(self.root, payload_again, reader.read)
        finally:
            reader.close()
        self.assertEqual(summary["pin_states"], {"ALREADY_BLOB_IDENTITY": 1})
        self.assertEqual(summary["conversions"], [])
        self.assertEqual(json.dumps(migrated, indent=2, ensure_ascii=False) + "\n",
                         (self.root / tool.ASSESSMENTS_REL).read_text(encoding="utf-8"))

    def test_apply_refuses_a_dirty_tracked_checkout(self):
        (self.root / "source.txt").write_bytes(b"edited\n")
        before = (self.root / tool.ASSESSMENTS_REL).read_bytes()
        code, output = self.run_main(["--out", "build/r", "--apply"])
        self.assertEqual(code, 2)
        self.assertIn("REFUSED", output)
        self.assertEqual((self.root / tool.ASSESSMENTS_REL).read_bytes(), before)

    def test_an_observation_is_never_overwritten(self):
        self.assertEqual(self.run_main(["--out", "build/once"])[0], 0)
        code, _ = self.run_main(["--out", "build/once"])
        self.assertNotEqual(code, 0)
        self.assertEqual(sorted(path.name for path in (self.root / "build/once").iterdir()),
                         ["identity-reconciliation-report.json"])

    def test_the_controlled_register_is_now_in_the_current_identity_format(self):
        tool_root = Path(tool.__file__).resolve().parents[1]
        reader = tool.BlobReader(tool_root)
        try:
            payload_real, summary = tool.reconcile(
                tool_root, tool.load_json(tool_root / tool.ASSESSMENTS_REL), reader.read)
        finally:
            reader.close()
        self.assertEqual(summary["unreconciled"], [])
        self.assertEqual(summary["conversions"], [])
        self.assertEqual(summary["pin_states"], {"ALREADY_BLOB_IDENTITY": 3136})
        self.assertEqual(summary["review_depth_counts"],
                         {"DISCOVERY_ONLY": 4, "EVIDENCE_GAP_ONLY": 246,
                          "SOURCE_INSPECTION_ONLY": 176})
        self.assertEqual(payload_real["schema"], tool.SCHEMA)


if __name__ == "__main__":
    unittest.main()
