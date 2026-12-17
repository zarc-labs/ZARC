"""Verify that independent review inputs use their declared committed sources."""
# SPDX-License-Identifier: Apache-2.0
import hashlib
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from engineering.pipeline.generate_independent_review_pack import ARC, REQ, ROOT, committed_sources, pack, read


class IndependentReviewPackTests(unittest.TestCase):
    def test_committed_sources_ignore_untracked_and_edited_files(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            subprocess.run(["git", "init", "-q", root], check=True)
            tracked = REQ / "sample.csv"
            (root / tracked).parent.mkdir(parents=True)
            (root / tracked).write_bytes(b"ID,Scope\nA,LAB\n")
            subprocess.run(["git", "add", "--", tracked], cwd=root, check=True)
            subprocess.run(["git", "-c", "user.name=Review Fixture", "-c",
                            "user.email=review@example.invalid", "commit", "-qm", "fixture"], cwd=root, check=True)
            revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
            (root / tracked).write_bytes(b"ID,Scope\nA,changed\n")
            (root / REQ / "unexpected.csv").write_bytes(b"ID,Scope\nB,LAB\n")
            sources = committed_sources(root, revision)
            self.assertEqual(sources, {tracked: b"ID,Scope\nA,LAB\n"})
            self.assertEqual(read(root, tracked, "ID", sources=sources)["A"]["Scope"], "LAB")

    def test_live_pack_has_full_inventory_and_committed_manifest_digest(self):
        report = pack(ROOT)
        manifest = subprocess.check_output(
            ["git", "show", f"{report['source_commit']}:{(REQ / 'manifest.json').as_posix()}"], cwd=ROOT)
        self.assertEqual(report["requirements_manifest_sha256"], hashlib.sha256(manifest).hexdigest())
        self.assertEqual(len(report["requirements_and_clauses"]), 428)
        self.assertEqual(len(report["deliverables"]), 30)
        self.assertTrue(all(path.startswith((REQ.as_posix(), ARC.as_posix())) for path in report["source_sha256"]))
        self.assertEqual(report["approval"], "NOT RECORDED")

    def test_ragged_or_ambiguous_source_rows_are_rejected(self):
        path = Path("table.csv")
        for text in (b"ID,ID\nA,B\n", b"ID,Scope\nA\n", b"ID,Scope\nA,LAB,extra\n",
                     b"ID,Scope\nA,LAB\nA,HOST\n"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                read(ROOT, path, "ID", sources={path: text})

if __name__ == "__main__":
    unittest.main()
