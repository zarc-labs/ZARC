"""Regression cases for the architecture package verifier's document rules."""
# SPDX-License-Identifier: MIT
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from engineering.tooling.architecture import verify_architecture as check

ROOT = Path(__file__).resolve().parents[1]
ENV = dict(os.environ)
ENV["PYTHONPATH"] = os.pathsep.join((str(ROOT / "src"), str(ROOT)))


class ImportBehaviourTests(unittest.TestCase):
    def test_importing_the_module_runs_no_verification(self):
        # Repository verification at import time can terminate the importer, so
        # the module must stay inert until `verify()` is called.
        result = subprocess.run([sys.executable, "-c",
                                 "import engineering.tooling.architecture.verify_architecture"],
                                cwd=ROOT, capture_output=True, text=True, env=ENV)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")


class RepositoryTests(unittest.TestCase):
    def test_the_committed_package_passes(self):
        self.assertEqual(check.verify(), [])


class RegisterTests(unittest.TestCase):
    def test_the_deliverable_register_has_exactly_thirty_draft_rows(self):
        rows = check.REGISTER_ROW.findall((check.ARCH / "README.md").read_text(encoding="utf-8"))
        self.assertEqual([row[0] for row in rows], [f"ARC-{number:03d}" for number in range(1, 31)])
        self.assertEqual({row[3].strip() for row in rows}, {"Draft"})

    def test_anchor_slugs_follow_heading_text(self):
        slugs = check.heading_slugs("# 5. Scope and *goals*\n## 5.1 A [link](x.md) heading\n")
        self.assertEqual(slugs, {"5-scope-and-goals", "51-a-link-heading"})


class IdentifierTests(unittest.TestCase):
    def test_two_digit_suffixes_are_requirement_references(self):
        # The register contains ZARC-R3-AD-01; a three-digit rule would miss it.
        self.assertEqual(check.REQUIREMENT.findall("see ZARC-R3-AD-01 and ZARC-VER-003"),
                         ["ZARC-R3-AD-01", "ZARC-VER-003"])

    def test_a_scoped_clause_is_not_reduced_to_its_parent(self):
        text = "see ZARC-VER-003.1"
        self.assertEqual(check.CLAUSE.findall(text), ["ZARC-VER-003.1"])
        self.assertEqual(check.REQUIREMENT.findall(check.CLAUSE.sub(" ", text)), [])

    def test_a_decorative_range_is_not_a_reference(self):
        self.assertEqual(check.REQUIREMENT.findall("ZARC-RT-0xx and ZARC-HOST-*"), [])


class EvidenceTests(unittest.TestCase):
    def test_a_path_or_a_tool_makes_evidence_resolve(self):
        self.assertTrue(check.evidence_resolves("see [README](README.md)"))
        self.assertTrue(check.evidence_resolves("`python src/engineering/tooling/architecture/verify_architecture.py`"))
        self.assertFalse(check.evidence_resolves("[gone](no-such-file.md)"))
        self.assertFalse(check.evidence_resolves("`python src/engineering/tooling/architecture/absent.py`"))
        self.assertFalse(check.evidence_resolves("reviewed by the team"))

    def test_register_identity_must_be_a_commit(self):
        self.assertEqual(check.git_object_type("0" * 40), None)
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        self.assertEqual(check.git_object_type(head), "commit")


class ErrorRegisterTests(unittest.TestCase):
    def test_every_error_is_written_even_beyond_the_console_limit(self):
        errors = [f"error {index}" for index in range(80)]
        with tempfile.TemporaryDirectory() as temp:
            path = check.write_register(errors, Path(temp) / "errors.json")
            payload = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(payload["count"], 80)
        self.assertEqual(payload["errors"], errors)


if __name__ == "__main__":
    unittest.main()
