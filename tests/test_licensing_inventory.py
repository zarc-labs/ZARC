"""Licensing review inputs must never imply authorization."""
# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from engineering.tooling.verification.licensing_inventory import build, main, observations


class LicensingInventoryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        (self.root / "a.py").write_text("# SPDX-License-Identifier: MIT\n", encoding="utf-8")
        vendor = self.root / "website/vendor"
        vendor.mkdir(parents=True)
        (vendor / "lib.js").write_text("// SPDX-License-Identifier: MIT\n", encoding="utf-8")
        (self.root / "image.bin").write_bytes(b"\x00\xff")
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")

    def git(self, *args):
        return subprocess.check_output(["git", "-c", "commit.gpgsign=false", *args], cwd=self.root)

    def test_inventory_is_not_approval(self):
        report = build(self.root)
        self.assertEqual(report["file_count"], 3)
        self.assertEqual(report["unreviewed"], 3)
        rows = {r["path"]: r for r in report["files"]}
        self.assertEqual(rows["a.py"]["spdx_header"], ["MIT"])
        self.assertEqual(rows["website/vendor/lib.js"]["queue"], "THIRD_PARTY_REVIEW")
        self.assertEqual(rows["image.bin"]["queue"], "BINARY_OR_EMPTY_REVIEW")
        self.assertIsNone(rows["a.py"]["review"])

    def test_stale_review_and_vendor_relabel_rejected(self):
        report = build(self.root)
        vendor = next(r for r in report["files"] if r["path"].endswith("lib.js"))
        entry = {"path": vendor["path"], "blob": vendor["blob"],
                 "reviewer": "fixture", "basis": "fixture only",
                 "disposition": "FIRST_PARTY_AUTHORIZED"}
        review = {"source_commit": report["source_commit"], "files": [entry]}
        with self.assertRaisesRegex(ValueError, "vendor material"):
            build(self.root, review)
        entry["disposition"] = "THIRD_PARTY_RETAIN"
        self.assertEqual(build(self.root, review)["unreviewed"], 2)
        entry["blob"] = "0" * 40
        with self.assertRaisesRegex(ValueError, "stale"):
            build(self.root, review)

    def test_review_envelope_and_unknown_paths_refused(self):
        report = build(self.root)
        revision = report["source_commit"]
        for invalid in ({}, [], {"source_commit": revision, "files": {}},
                        {"source_commit": revision, "files": [], "approval": True}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                build(self.root, invalid)
        entry = {"path": "absent.py", "blob": None,
                 "reviewer": "fixture", "basis": "fixture only",
                 "disposition": "FIRST_PARTY_AUTHORIZED"}
        with self.assertRaises(ValueError):
            build(self.root, {"source_commit": revision, "files": [entry]})
        row = report["files"][0]
        entry.update(path=row["path"], blob=row["blob"], disposition=[])
        with self.assertRaises(ValueError):
            build(self.root, {"source_commit": revision, "files": [entry]})
        entry["disposition"] = "THIRD_PARTY_RETAIN"
        entry["approval"] = True
        with self.assertRaises(ValueError):
            build(self.root, {"source_commit": revision, "files": [entry]})

    def test_duplicate_json_fields_refused(self):
        report = build(self.root)
        review = self.root / "review.json"
        out = self.root / "out.json"
        review.write_text('{"source_commit":' + json.dumps(report["source_commit"])
                          + ',"files":[],"files":[]}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "duplicate JSON field"):
            main(["--root", str(self.root), "--review", str(review), "--out", str(out)])
        self.assertFalse(out.exists())

    def test_changed_checkout_refused(self):
        with patch("engineering.tooling.verification.licensing_inventory.identity",
                   return_value="changed"):
            with self.assertRaisesRegex(ValueError, "checkout changed"):
                build(self.root)

    def test_controlled_artifacts_not_inferred_original(self):
        self.assertEqual(observations("docs/requirements/5.0.0/trace.csv", b"a,b")["queue"],
                         "CONTROLLED_ARTIFACT_REVIEW")


if __name__ == "__main__":
    unittest.main()
