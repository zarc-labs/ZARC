# SPDX-License-Identifier: Apache-2.0
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from engineering.tooling.verification.migration_references import REPOSITORIES, strict_object, verify


class MigrationReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.holder = TemporaryDirectory()
        cls.root = Path(cls.holder.name)
        subprocess.run(["git", "init", "-q", str(cls.root)], check=True, capture_output=True)
        cls.old = cls.commit("old.txt", "original")
        cls.new = cls.commit("new.txt", "successor")
        cls.subtree = cls.commit("sub/child.txt", "subtree")
        subprocess.run(["git", "-C", str(cls.root), "update-ref", "HEAD", cls.new], check=True, capture_output=True)
        cls.document = {
            "schema": "zarc.zero-legacy-migration-inventory/1",
            "legs": [{"id": "ZL-LEG-01",
                      "from": {"repository": REPOSITORIES[0], "revision": cls.old, "paths": ["old.txt:12"]},
                      "to": {"repository": REPOSITORIES[1], "revision": cls.new, "paths": ["new.txt"]}}],
        }
        cls.roots = {repository: cls.root for repository in REPOSITORIES}

    @classmethod
    def tearDownClass(cls):
        cls.holder.cleanup()

    @classmethod
    def commit(cls, path, content):
        def run(*arguments, data):
            return subprocess.check_output(["git", "-C", str(cls.root), *arguments], input=data,
                                           stderr=subprocess.PIPE, env={**os.environ,
                                           "GIT_AUTHOR_NAME": "Migration Fixture", "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
                                           "GIT_COMMITTER_NAME": "Migration Fixture", "GIT_COMMITTER_EMAIL": "fixture@example.invalid"}).decode().strip()
        blob = run("hash-object", "-w", "--stdin", data=content.encode())
        parts = path.split("/")
        tree = run("mktree", data=f"100644 blob {blob}\t{parts[-1]}\n".encode())
        for directory in reversed(parts[:-1]):
            tree = run("mktree", data=f"040000 tree {tree}\t{directory}\n".encode())
        return run("commit-tree", tree, data=b"fixture\n")

    def report(self, document=None, roots=None):
        return verify(document or self.document, roots or self.roots)

    def changed(self):
        return copy.deepcopy(self.document)

    def test_paths_resolve_at_their_own_revision_not_head(self):
        report = self.report()
        self.assertEqual(report["status"], "PASS")
        self.assertEqual((report["references"], report["resolved"]), (2, 2))
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(report["independent_review"], "NOT RUN")

    def test_wrong_revision_and_missing_path_fail(self):
        for revision, path in ((self.new, "old.txt"), ("f" * 40, "old.txt"), (self.old, "missing.txt")):
            with self.subTest(revision=revision, path=path):
                document = self.changed()
                document["legs"][0]["from"].update(revision=revision, paths=[path])
                self.assertEqual(self.report(document)["status"], "FAIL")

    def test_non_commit_revision_fails(self):
        tree = subprocess.check_output(["git", "-C", str(self.root), "rev-parse", self.old + "^{tree}"]).decode().strip()
        document = self.changed()
        document["legs"][0]["from"]["revision"] = tree
        self.assertEqual(self.report(document)["status"], "FAIL")

    def test_wrong_repository_is_not_replaced_by_local_checkout(self):
        with TemporaryDirectory() as holder:
            subprocess.run(["git", "init", "-q", holder], check=True, capture_output=True)
            roots = {**self.roots, REPOSITORIES[1]: Path(holder)}
            self.assertEqual(self.report(roots=roots)["status"], "FAIL")
        document = self.changed()
        document["legs"][0]["to"]["repository"] = "unknown/repository"
        with self.assertRaisesRegex(ValueError, "checkout required"):
            self.report(document)

    def test_missing_or_symbolic_revision_is_not_success(self):
        for revision in (None, "HEAD", "record-specific bases"):
            document = self.changed()
            document["legs"][0]["from"]["revision"] = revision
            self.assertEqual(self.report(document)["status"], "FAIL")

    def test_descriptive_exceptions_are_explicit_and_not_counted_as_resolved(self):
        document = self.changed()
        document["legs"][0]["from"].update(revision=None, paths=["proposed future file"])
        document["reference_exceptions"] = [{"leg": "ZL-LEG-01", "endpoint": "from", "index": 0,
                                             "path": "proposed future file", "revision": None,
                                             "kind": "unbound", "reason": "No admitted target revision exists."}]
        report = self.report(document)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["resolved"], 1)
        self.assertEqual(len(report["exceptions"]), 1)
        document["legs"][0]["from"]["paths"][0] = "different description"
        with self.assertRaisesRegex(ValueError, "no longer matches"):
            self.report(document)

    def test_bound_path_cannot_hide_as_unbound(self):
        document = self.changed()
        document["reference_exceptions"] = [{"leg": "ZL-LEG-01", "endpoint": "from", "index": 0,
                                             "path": "old.txt:12", "revision": self.old,
                                             "kind": "unbound", "reason": "not a valid exclusion"}]
        with self.assertRaisesRegex(ValueError, "bound reference"):
            self.report(document)

    def test_duplicate_and_unused_exceptions_fail(self):
        exception = {"leg": "ZL-LEG-99", "endpoint": "from", "index": 0, "path": "unused",
                     "revision": None, "kind": "unbound", "reason": "No reference."}
        for entries in ([exception], [exception, exception]):
            document = self.changed()
            document["reference_exceptions"] = entries
            with self.assertRaises(ValueError):
                self.report(document)

    def test_malformed_records_are_named_rather_than_raising_key_or_type_errors(self):
        """H3: a bad exception row or leg must name itself, not surface a bare missing-key repr."""
        for entries in ([{"leg": "ZL-LEG-01", "kind": "prose", "reason": "no endpoint key"}],
                        [{"leg": "ZL-LEG-01", "endpoint": "from", "kind": "prose", "reason": "no index"}],
                        ["not a record"], {"leg": "ZL-LEG-01", "endpoint": "from", "index": 0}):
            document = self.changed()
            document["reference_exceptions"] = entries
            with self.subTest(entries=entries), self.assertRaisesRegex(
                    ValueError, "invalid reference exception record|must be a list"):
                self.report(document)
        for leg in (["not a leg"], {"id": "ZL-LEG-02"}, {"id": "ZL-LEG-02", "to": {}}):
            document = self.changed()
            document["legs"] = [leg]
            with self.subTest(leg=leg), self.assertRaisesRegex(
                    ValueError, "invalid migration leg|has no from endpoint"):
                self.report(document)

    def test_subtree_patterns_require_committed_matches(self):
        document = self.changed()
        document["legs"][0]["from"] = {"repository": REPOSITORIES[0], "revision": self.old,
                                          "path_pattern": "missing/**"}
        self.assertEqual(self.report(document)["status"], "FAIL")
        document["legs"][0]["from"].update(revision=self.subtree, path_pattern="sub/**")
        report = self.report(document)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["patterns"][0]["files"], 1)
        document["legs"][0]["from"]["path_pattern"] = "unsupported/*.txt"
        with self.assertRaisesRegex(ValueError, "unsupported subtree"):
            self.report(document)

    def test_invalid_paths_fail_before_git(self):
        for path in ("../old.txt", "/old.txt", "C:/old.txt", "old.txt\n", "old.txt:0", "old\\file", "-old.txt"):
            document = self.changed()
            document["legs"][0]["from"]["paths"] = [path]
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "repository-relative"):
                self.report(document)

    def test_cli_fails_then_passes_after_reference_is_corrected(self):
        with TemporaryDirectory() as holder:
            inventory, output = Path(holder) / "inventory.json", Path(holder) / "report.json"
            document = self.changed()
            command = [sys.executable, "-m", "engineering", "verification", "migration-references",
                       "--root", str(self.root), "--studio-root", str(self.root), "--oaif-root", str(self.root),
                       "--inventory", str(inventory), "--out", str(output)]
            document["legs"][0]["from"]["paths"] = ["missing.txt"]
            inventory.write_text(json.dumps(document), encoding="utf-8")
            result = subprocess.run(command, capture_output=True)
            self.assertEqual(result.returncode, 1, result.stderr.decode())
            self.assertEqual(json.loads(output.read_text())["status"], "FAIL")
            inventory.write_text(json.dumps(self.document), encoding="utf-8")
            result = subprocess.run(command, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            self.assertEqual(json.loads(output.read_text())["resolved"], 2)

    def test_duplicate_json_fields_and_legs_fail(self):
        with self.assertRaisesRegex(ValueError, "duplicate JSON"):
            json.loads('{"legs": [], "legs": []}', object_pairs_hook=strict_object)
        document = self.changed()
        document["legs"].append(copy.deepcopy(document["legs"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate migration leg"):
            self.report(document)


if __name__ == "__main__":
    unittest.main()
