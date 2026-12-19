"""Licensing review inputs must never imply authorization."""
# SPDX-License-Identifier: Apache-2.0
import contextlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from engineering.tooling.verification.aggregate_verification import (
    GATE_WORKFLOWS, PREMERGE_GATES, _runnable_lines)
from engineering.tooling.verification.licensing_inventory import (
    HEADER_LINE_LIMIT, annotation_findings, build, is_annotated, license_declaration_findings,
    main, matches, observations, coverage_report, reuse_annotations)

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github/workflows"


def reuse_toml(blocks):
    """Render REUSE.toml the way the repository writes it: the key is `path`, singular.

    A block may instead supply `raw`, emitted verbatim, for the malformed cases.
    """
    out = ["version = 1", ""]
    for block in blocks:
        raw = block.get("raw")
        if raw is not None:
            out.append(raw.rstrip("\n"))
            out.append("")
            continue
        out.append("[[annotations]]")
        key = "paths" if block.get("paths") is not None else "path"
        patterns = block.get(key)
        if patterns is not None:
            out.append("%s = [%s]" % (key, ", ".join(json.dumps(p) for p in patterns)))
        if "precedence" in block:
            out.append('precedence = "%s"' % block["precedence"])
        if block.get("SPDX-FileCopyrightText") is not None:
            out.append('SPDX-FileCopyrightText = "%s"' % block["SPDX-FileCopyrightText"])
        elif block.get("omit_copyright") is None:
            out.append('SPDX-FileCopyrightText = "fixture"')
        if "SPDX-License-Identifier" in block:
            if block["SPDX-License-Identifier"] is not None:
                out.append('SPDX-License-Identifier = "%s"' % block["SPDX-License-Identifier"])
        else:
            # A block with no licence id is the very defect the module reports, so the
            # default here is what makes the coverage tests about coverage. A block that
            # spells the key with an explicit None asks for the key to be omitted and is
            # the malformed case.
            out.append('SPDX-License-Identifier = "MIT"')
        out.append("")
    return "\n".join(out) + "\n"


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


class CoverageTests(unittest.TestCase):
    """Residual M33: a file that states no licence anywhere must refuse the merge."""

    ROOT = Path(__file__).resolve().parents[1]

    def repo(self, files, blocks=None):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        subprocess.check_call(["git", "init", "-q"], cwd=root)
        subprocess.check_call(["git", "config", "user.name", "Fixture"], cwd=root)
        subprocess.check_call(["git", "config", "user.email", "fixture@example.invalid"],
                              cwd=root)
        for name, text in files.items():
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        if blocks is not None:
            (root / "REUSE.toml").write_text(reuse_toml(blocks), encoding="utf-8")
        subprocess.check_call(["git", "add", "-A"], cwd=root)
        subprocess.check_call(["git", "-c", "commit.gpgsign=false", "commit", "-qm", "fixture"],
                              cwd=root)
        return root

    def findings(self, root):
        return license_declaration_findings(root)

    def test_root_licence_texts_leave_the_undeclared_queue(self):
        for name in ("LICENSE", "LICENSE-MIT", "NOTICE", "LICENSES/MIT.txt"):
            with self.subTest(path=name):
                self.assertEqual(observations(name, b"MIT License\n\nPermission is granted.")["queue"],
                                 "LICENSE_TEXT_REVIEW")
        # The root-name rule is not a substring match: a document *about* licences
        # belongs in the queue a human reads, not in the licence-text queue.
        self.assertEqual(
            observations("docs/architecture/5.0.0/zarc-license-framework.md", b"# Licence\n")["queue"],
            "CONTROLLED_ARTIFACT_REVIEW")
        self.assertEqual(observations("tools/license-helper.py", b"print(1)\n")["queue"],
                         "UNDECLARED_OR_AGGREGATE_REVIEW")

    def test_an_undeclared_unannotated_file_is_named_and_refuses(self):
        root = self.repo({"head.py": "# SPDX-License-Identifier: MIT\n",
                          "notes.txt": "nothing here\n"},
                         blocks=[{"path": ["REUSE.toml"]}])
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            rc = main(["--root", str(root), "--require-annotated"])
        self.assertEqual(rc, 1)
        self.assertIn("notes.txt", stderr.getvalue())
        self.assertNotIn("head.py", stderr.getvalue())
        # Removing the offending file clears it, so the refusal is about the file.
        (root / "notes.txt").unlink()
        subprocess.check_call(["git", "add", "-A"], cwd=root)
        subprocess.check_call(["git", "-c", "commit.gpgsign=false", "commit", "-qm", "drop"],
                              cwd=root)
        self.assertEqual(self.findings(root), [])

    def test_a_licence_text_does_not_have_to_declare_itself_again(self):
        root = self.repo({"NOTICE": "ZARC\n", "notes.txt": "ZARC\n",
                          "LICENSES/MIT.txt": "MIT License\n"},
                         blocks=[{"path": ["REUSE.toml"]}])
        self.assertEqual(self.findings(root),
                         ['1 tracked files carry neither an SPDX-License-Identifier header in '
                          'the first 80 lines nor a REUSE.toml annotation: notes.txt'])

    def test_every_annotation_block_is_read(self):
        root = self.repo({"head.py": "# SPDX-License-Identifier: MIT\n",
                          "docs/guide.md": "text\n", "vendor/blob.bin": "x\n"},
                         blocks=[{"path": ["REUSE.toml", "docs/**"]},
                                 {"path": ["vendor/**"],
                                  "SPDX-License-Identifier": "Apache-2.0"}])
        self.assertEqual(self.findings(root), [])
        annotations, _ = reuse_annotations(root)
        self.assertEqual([item["license"] for item in annotations], ["MIT", "Apache-2.0"])
        # A reader that stopped at the first block - what tests/test_reuse_coverage.py
        # did - sees a different tree: the same files, one of them undeclared.
        self.assertEqual(license_declaration_findings(root, annotations=annotations[:1]),
                         ['1 tracked files carry neither an SPDX-License-Identifier header in '
                          'the first 80 lines nor a REUSE.toml annotation: vendor/blob.bin'])
        self.assertFalse(any(matches(pattern, "vendor/blob.bin")
                             for pattern in annotations[0]["patterns"]))
        self.assertTrue(any(matches(pattern, "vendor/blob.bin")
                            for pattern in annotations[1]["patterns"]))

    def test_a_subtree_annotation_covers_new_files_and_a_pattern_that_matches_nothing_is_dead(self):
        root = self.repo({"docs/deep/nested/file.md": "text\n"},
                         blocks=[{"path": ["REUSE.toml", "docs/**"]}])
        self.assertEqual(self.findings(root), [])
        (root / "docs/deep/nested/file.md").unlink()
        (root / "docs/deep/nested/other.md").write_text("text\n", encoding="utf-8")
        subprocess.check_call(["git", "add", "-A"], cwd=root)
        subprocess.check_call(["git", "-c", "commit.gpgsign=false", "commit", "-qm", "move"],
                              cwd=root)
        self.assertEqual(self.findings(root), [])
        root2 = self.repo({"docs/a.md": "text\n"},
                          blocks=[{"path": ["REUSE.toml", "docs/**", "schemas/**"]}])
        self.assertIn("schemas/**", "".join(annotation_findings(root2, reuse_annotations(root2)[0])))

    def test_unusable_reuse_file_is_a_measurement_failure_not_a_pass(self):
        root = self.repo({"a.txt": "text\n"})  # no REUSE.toml at all
        with self.assertRaisesRegex(ValueError, "absent"):
            reuse_annotations(root)
        broken = self.repo({"a.txt": "text\n"}, blocks=[{"path": ["REUSE.toml"]}])
        (broken / "REUSE.toml").write_text("version = 1\n[[annotations\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "unreadable"):
            reuse_annotations(broken)
        empty = self.repo({"a.txt": "text\n"}, blocks=[{"path": ["REUSE.toml"]}])
        (empty / "REUSE.toml").write_text("version = 1\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "no usable"):
            reuse_annotations(empty)

    def test_a_block_that_declares_nothing_useful_is_reported(self):
        root = self.repo({"a.py": "# SPDX-License-Identifier: MIT\n", "b.txt": "text\n"},
                         blocks=[{"path": ["b.txt"], "SPDX-License-Identifier": None}])
        findings = " | ".join(reuse_annotations(root)[1])
        self.assertIn("declares no SPDX-License-Identifier", findings)
        wrong_key = self.repo({"b.txt": "text\n"})
        (wrong_key / "REUSE.toml").write_text(
            'version = 1\n\n[[annotations]]\npaths = ["b.txt"]\n'
            'SPDX-FileCopyrightText = "fixture"\nSPDX-License-Identifier = "MIT"\n', encoding="utf-8")
        subprocess.check_call(["git", "add", "-A"], cwd=wrong_key)
        subprocess.check_call(["git", "-c", "commit.gpgsign=false", "commit", "-qm", "keys"],
                              cwd=wrong_key)
        self.assertIn("spells it 'path'", " | ".join(reuse_annotations(wrong_key)[1]))
        bad_precedence = self.repo({"b.txt": "text\n"},
                                   blocks=[{"path": ["REUSE.toml", "b.txt"], "precedence": "closest!"}])
        self.assertIn("precedence", " | ".join(reuse_annotations(bad_precedence)[1]))

    def test_a_comment_is_not_an_spdx_header(self):
        # The header reader is line-bounded; a file whose only mention of the token
        # sits below those lines is undeclared, which is what makes the 80-line
        # window a claim rather than a guess.
        late = "x\n" * HEADER_LINE_LIMIT + "# SPDX-License-Identifier: MIT\n"
        self.assertEqual(observations("late.py", late.encode("utf-8"))["spdx_header"], [])
        early = "# SPDX-License-Identifier: MIT\n" + "x\n" * HEADER_LINE_LIMIT
        self.assertEqual(observations("early.py", early.encode("utf-8"))["spdx_header"], ["MIT"])

    def test_the_shipped_tree_is_fully_declared(self):
        report = coverage_report(self.ROOT)
        self.assertEqual(report["findings"], [])
        self.assertGreaterEqual(report["annotation_entries"], 7)
        self.assertGreaterEqual(report["annotation_patterns"], 1500)
        self.assertEqual(report["tracked_files"], report["header_declared"]
                         + report["annotation_only"] + report["licence_texts"])
        self.assertEqual(report["undeclared_unannotated"], 0)

    def test_the_coverage_check_needs_no_provisioning_and_the_fast_path_runs_it(self):
        sources = [self.ROOT / "src/engineering/tooling/verification/licensing_inventory.py",
                   self.ROOT / "src/engineering/tooling/verification/source_quality.py"]
        for path in sources:
            self.assertIsNone(re.search(r"^\s*(import|from)\s+yaml\b",
                                        path.read_text(encoding="utf-8"), re.M),
                              f"{path.name} imports yaml, so it cannot run on the fast path")
        probe = (
            "import sys\n"
            "class Blocked:\n"
            "    def find_spec(self, fullname, path=None, target=None):\n"
            "        if fullname == 'yaml' or fullname.startswith('yaml.'):\n"
            "            raise ImportError('fast-path profile: yaml is not installed')\n"
            "sys.meta_path.insert(0, Blocked())\n"
            "from engineering.tooling.verification import licensing_inventory\n"
            "print('PROBE import-ok')\n")
        result = subprocess.run([sys.executable, "-c", probe], cwd=self.ROOT,
                                capture_output=True, text=True, env=dict(os.environ, PYTHONPATH="src"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PROBE import-ok", result.stdout)
        executed = set()
        for name in PREMERGE_GATES:
            path = WORKFLOWS / GATE_WORKFLOWS[name]
            self.assertTrue(path.is_file(), f"pre-merge gate {name} has no workflow file")
            executed.update(_runnable_lines(path.read_text(encoding="utf-8")))
        self.assertTrue(any("--require-annotated" in line for line in executed),
                        "the SPDX declaration coverage check is executed by no pre-merge gate, "
                        "so a file that states no licence would be certified only after merge")


if __name__ == "__main__":
    unittest.main()
