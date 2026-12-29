"""Test quality evidence scope, rejection paths and analyzer command inventory."""
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import subprocess
from threading import Barrier
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from engineering.tooling.verification.source_quality import (analysis_commands, analyze, attestations, CATEGORY_SUFFIXES,
                                  cleanup_findings, coding_findings, coverage, identical_blob_groups, inventory, load_json,
                                  review_dispositions, screening_verdict)


class SourceQualityTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Quality fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        (self.root / "a.py").write_bytes(b"value = 1\n")
        (self.root / "b.c").write_bytes(b"int value;\n")
        (self.root / "image.bin").write_bytes(b"\x00\xff")
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")
        self.revision, self.files = inventory(self.root)

    def git(self, *args):
        return subprocess.check_output(["git", "-c", "commit.gpgsign=false", *args], cwd=self.root)

    def test_inventory_and_clean_checkout(self):
        self.assertEqual(len(self.files), 3)
        self.assertIsNone(self.files[2]["lines"])
        self.assertEqual(self.files[0]["coding"], "PASS")
        (self.root / "a.py").write_text("value = 2\n")
        with self.assertRaisesRegex(ValueError, "not clean"):
            inventory(self.root)

    def test_inventory_retains_blob_size_and_git_mode(self):
        rows = {row["path"]: row for row in self.files}
        self.assertEqual(rows["a.py"]["bytes"], len(b"value = 1\n"))
        self.assertEqual(rows["a.py"]["git_mode"], "100644")
        self.assertEqual(rows["image.bin"]["bytes"], 2)

    def test_invalid_attestation_container_or_category_refused(self):
        for value in (None, {"source_commit": self.revision, "unexpected": []},
                      {"source_commit": self.revision, "manual": {}},
                      {"source_commit": self.revision, "manual": [None]}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                attestations(self.revision, self.files, value)


    def test_disposition_review_is_exact_complete_and_never_implicit(self):
        def row(source):
            return {**{key: source[key] for key in ("path", "blob", "git_mode", "bytes")},
                    "disposition": "RETAIN", "owner": "fixture",
                    "evidence": "synthetic fixture", "reason": "fixture scope", "decision": "CLOSED"}
        records = [row(source) for source in self.files]
        supplied = {"source_commit": self.revision, "dispositions": records}
        self.assertTrue(review_dispositions(self.revision, self.files, supplied)["dispositions_complete"])
        missing = review_dispositions(self.revision, self.files, dict(supplied, dispositions=records[:-1]))
        self.assertFalse(missing["dispositions_complete"])
        self.assertEqual(missing["missing"], [self.files[-1]["path"]])
        records[0]["decision"] = "OPEN"
        self.assertEqual(review_dispositions(self.revision, self.files, supplied)["unresolved"],
                         [records[0]["path"]])
        for bad in (dict(records[0], blob="0"*40), dict(records[0], bytes=True),
                    dict(records[0], git_mode="100755"), dict(records[0], disposition="UNKNOWN")):
            with self.assertRaises(ValueError):
                review_dispositions(self.revision, self.files, dict(supplied, dispositions=[bad]))
        with self.assertRaises(ValueError):
            review_dispositions(self.revision, self.files, dict(supplied, dispositions=records + records))

    def test_cleanup_rules(self):
        for name in ("build/report.json", "website/local-assets/car.glb",
                     "src/__pycache__/module.pyc", ".venv/bin/python",
                     "tests/.pytest_cache/state", "pkg.egg-info/PKG-INFO",
                     "htmlcov/index.html", ".coverage.worker", "notes~",
                     "test.swp", ".DS_Store", "Thumbs.db", "module.pyo"):
            with self.subTest(name=name):
                self.assertTrue(cleanup_findings(name))
        for name in ("docs/requirements/software-requirements.pdf",
                     "simulation/vehicle/build/config.json", "website/assets/model.glb",
                     "tests/fixtures/prj.conf", "src/build.py"):
            with self.subTest(name=name):
                self.assertEqual(cleanup_findings(name), [])

    def test_cleanup_inventory_and_identical_blobs(self):
        generated = self.root / "build"
        generated.mkdir()
        (generated / "report.json").write_bytes(b"{}")
        (self.root / "copy.py").write_bytes(b"value = 1\n")
        self.git("add", ".")
        self.git("commit", "-qm", "cleanup fixture")
        _, files = inventory(self.root)
        rows = {row["path"]: row for row in files}
        self.assertTrue(rows["build/report.json"]["cleanup_findings"])
        self.assertEqual(rows["a.py"]["cleanup_findings"], [])
        self.assertIn(["a.py", "copy.py"], identical_blob_groups(files))

    def test_coding_rules(self):
        self.assertEqual(coding_findings(b"value = 1\n", ".py"), [])
        self.assertEqual(coding_findings(b"\tvalue = 1 \r\n", ".py"),
                         ["use LF and a final newline", "1: trailing whitespace", "1: tab indentation"])
        self.assertTrue(coding_findings(b"\xff", ".c"))
        self.assertTrue(coding_findings(b"\xef\xbb\xbf\x00", ".js"))
        self.assertTrue(coding_findings(b"int x;", ".c"))

    def test_missing_and_complete_attestations(self):
        supplied = {"source_commit": self.revision}
        self.assertFalse(attestations(self.revision, self.files, supplied)["manual"]["attestations_complete"])
        supplied["manual"] = [dict(path=row["path"], blob=row["blob"], lines=row["lines"],
                                   reviewer="fixture", evidence="fixture report", decision="CLOSED") for row in self.files]
        native = self.files[1]
        supplied["misra"] = [dict(path=native["path"], blob=native["blob"], reviewer="fixture",
                                  evidence="report", decision="CLOSED", standards=["MISRA C:2025"],
                                  configuration="fixture", guideline_plan="plan", deviation_register="none",
                                  scope_rationale="C translation unit")]
        self.assertTrue(all(row["attestations_complete"] for row in
                            attestations(self.revision, self.files, supplied).values()))
        supplied["misra"][0]["standards"] = ["MISRA C++:2023 TC1:2026"]
        with self.assertRaisesRegex(ValueError, "wrong language"):
            attestations(self.revision, self.files, supplied)
        supplied["manual"][0]["lines"] = 0
        with self.assertRaisesRegex(ValueError, "incomplete line"):
            attestations(self.revision, self.files, supplied)

    def test_stale_and_duplicate_records(self):
        with self.assertRaisesRegex(ValueError, "revision mismatch"):
            attestations(self.revision, self.files, {"source_commit": "old"})
        row = dict(path="a.py", blob=self.files[0]["blob"], lines=1,
                   reviewer="fixture", evidence="report", decision="OPEN")
        supplied = {"source_commit": self.revision, "manual": [row, row]}
        with self.assertRaisesRegex(ValueError, "invalid or stale"):
            attestations(self.revision, self.files, supplied)

    def test_static_scope_and_tool_failures(self):
        commands = analysis_commands(self.files)
        self.assertEqual(commands["python"][1], ["./a.py"])
        self.assertEqual(commands["misra_c_screening"][1], ["./b.c"])
        out = self.root / "evidence"
        out.mkdir()
        with patch("engineering.tooling.verification.source_quality.subprocess.run", side_effect=FileNotFoundError("missing")):
            report = analyze(self.root, out, self.files)
        self.assertEqual(report["native_c"]["status"], "ERROR")
        self.assertEqual(report["javascript"]["status"], "NOT APPLICABLE")

    def test_screening_refuses_unverified_skips_and_partial_ledgers(self):
        """NOT APPLICABLE must be corroborated by the inventory; a ledger must cover every category."""
        def ledger(**overrides):
            rows = {name: {"status": "NOT APPLICABLE", "paths": []} for name in CATEGORY_SUFFIXES}
            for name, (status, paths) in overrides.items():
                rows[name] = {"status": status, "paths": paths}
            return rows

        ran = dict(python=("PASS", ["./a.py"]), native_c=("PASS", ["./b.c"]),
                   misra_c_screening=("PASS", ["./b.c"]))
        clean = screening_verdict(ledger(**ran), self.files)
        self.assertTrue(clean["screening_pass"], clean["problems"])
        self.assertEqual(clean["categories_executed"], 3)

        # The same ledger in a tree that also carries JavaScript cannot certify: javascript
        # was skipped while the inventory has a file for it.
        with_js = self.files + [{"path": "c.js"}]
        refused = screening_verdict(ledger(**ran), with_js)
        self.assertFalse(refused["screening_pass"])
        self.assertIn("javascript", " ".join(refused["problems"]))

        # A PASS with no file behind it, an omitted category, and a ledger where nothing ran.
        self.assertFalse(screening_verdict(ledger(python=("PASS", [])), self.files)["screening_pass"])
        partial = screening_verdict({"python": {"status": "PASS", "paths": ["./a.py"]}}, self.files)
        self.assertFalse(partial["screening_pass"])
        self.assertIn("no analyzer evidence recorded", " ".join(partial["problems"]))
        empty_tree = [{"path": "notes.txt"}]
        nothing = screening_verdict(ledger(), empty_tree)
        self.assertFalse(nothing["screening_pass"])
        self.assertIn("actually ran", " ".join(nothing["problems"]))

    def test_exact_line_count_type(self):
        row = dict(path="a.py", blob=self.files[0]["blob"], lines=True,
                   reviewer="fixture", evidence="report", decision="CLOSED")
        for count in (True, 1.0, "1"):
            row["lines"] = count
            with self.subTest(count=count), self.assertRaisesRegex(ValueError, "incomplete line"):
                attestations(self.revision, self.files, {"source_commit": self.revision, "manual": [row]})

    def test_misra_editions_are_unique_strings(self):
        row = dict(path="b.c", blob=self.files[1]["blob"], reviewer="fixture",
                   evidence="report", decision="OPEN", configuration="fixture",
                   guideline_plan="plan", deviation_register="none", scope_rationale="C")
        for editions in (["MISRA C:2025", "MISRA C:2025"], [[]], [True]):
            row["standards"] = editions
            with self.subTest(editions=editions), self.assertRaisesRegex(ValueError, "invalid standards"):
                attestations(self.revision, self.files, {"source_commit": self.revision, "misra": [row]})

    def test_independent_analyzers_run_in_parallel(self):
        out = self.root / "parallel"
        out.mkdir()
        barrier = Barrier(3, timeout=5)

        def run(command, **kwargs):
            barrier.wait()
            kwargs["stdout"].write(command[0].encode("utf-8"))
            return subprocess.CompletedProcess(command, 0)

        with patch("engineering.tooling.verification.source_quality.subprocess.run", side_effect=run):
            report = analyze(self.root, out, self.files, jobs=3)
        self.assertEqual(list(report), list(analysis_commands(self.files)))
        self.assertEqual(sum(row["status"] == "PASS" for row in report.values()), 3)
        self.assertEqual(sum(row["status"] == "NOT APPLICABLE" for row in report.values()), 3)
        self.assertEqual((out / "python.log").read_bytes(), analysis_commands(self.files)["python"][0][0].encode("utf-8"))
        self.assertEqual((out / "native_c.log").read_bytes(), b"cppcheck")

    def test_hygiene_coverage_and_external_scope(self):
        (self.root / "notes.md").write_bytes(b"fixture\n")
        (self.root / "module.mjs").write_bytes(b"export const value = 1;\n")
        vendor = self.root / "website/vendor/three.min.js"
        vendor.parent.mkdir(parents=True)
        vendor.write_bytes(b"external fixture")
        self.git("add", ".")
        self.git("commit", "-qm", "coverage fixture")
        _, files = inventory(self.root)
        summary = coverage(files)
        self.assertEqual(summary["tracked_files"], len(files))
        self.assertEqual(summary["unmeasured_formats"], {".bin": 1, ".md": 1})
        self.assertEqual(summary["external_formats"], {".js": 1})
        self.assertEqual(summary["hygiene_checked"] + summary["external_files"]
                         + summary["unmeasured_files"], len(files))
        self.assertEqual(analysis_commands(files, python_executable="fixture-python")["python"][0][0],
                         "fixture-python")
        self.assertEqual(analysis_commands(files)["javascript"][1], ["./module.mjs"])

    def test_duplicate_attestation_field_refused(self):
        path = self.root / "attestations.json"
        path.write_text('{"source_commit": "a", "source_commit": "b"}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "duplicate JSON field: source_commit"):
            load_json(path)

    def test_invalid_parallelism_rejected(self):
        for jobs in (0, 7, True, 2.5):
            with self.subTest(jobs=jobs), self.assertRaisesRegex(ValueError, "analysis jobs"):
                analyze(self.root, self.root, self.files, jobs=jobs)

if __name__ == "__main__":
    unittest.main()
