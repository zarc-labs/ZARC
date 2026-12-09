"""Non-unittest references must be exact and cannot imply execution."""
# SPDX-License-Identifier: MIT
import copy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from engineering.pipeline.workflow_test_refs import (
    job_body,
    validate_workflow_test_refs,
    workflow_jobs,
)


class WorkflowTestReferenceTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.workflow = self.root / "workflow.yml"
        self.workflow.write_text("name: Fixture\njobs:\n  native:\n    steps:\n      - run: cc test.c -o test\n"
                                 "  host:\n    runs-on: ubuntu\n")
        (self.root / "test.c").write_text("int test(void) { CHECK(value == 1); return 0; }\n")
        self.link = {"workflow": "workflow.yml", "test_paths": ["test.c"],
                     "workflow_test_refs": [{"job": "native", "test_path": "test.c",
                                              "selector": "CHECK(value == 1)",
                                              "scope": "bounded fixture"}]}

    def test_exact_job_and_selector(self):
        self.assertEqual(validate_workflow_test_refs(self.root, self.link),
                         self.link["workflow_test_refs"])
        self.assertEqual(validate_workflow_test_refs(self.root, {}), [])

    def test_missing_and_ambiguous_source_anchor(self):
        for source in ("", "CHECK(value == 1); CHECK(value == 1);"):
            (self.root / "test.c").write_text(source)
            with self.assertRaisesRegex(ValueError, "missing or ambiguous"):
                validate_workflow_test_refs(self.root, self.link)

    def test_unknown_job_and_unlinked_path(self):
        for key, value in (("job", "retired"), ("test_path", "unlinked.c")):
            link = copy.deepcopy(self.link)
            link["workflow_test_refs"][0][key] = value
            with self.assertRaises(ValueError):
                validate_workflow_test_refs(self.root, link)

    def test_duplicates_and_unexpected_fields(self):
        duplicate = copy.deepcopy(self.link)
        duplicate["workflow_test_refs"] *= 2
        with self.assertRaisesRegex(ValueError, "duplicate"):
            validate_workflow_test_refs(self.root, duplicate)
        self.link["workflow_test_refs"][0]["execution"] = "PASS"
        with self.assertRaisesRegex(ValueError, "invalid workflow"):
            validate_workflow_test_refs(self.root, self.link)

    def test_workflow_layout_fails_closed(self):
        for content in ("jobs: {}", "jobs:\n  native:\n  native:\n", "jobs:\n  # empty\n"):
            with self.assertRaises(ValueError):
                workflow_jobs(content)

    def test_only_top_level_jobs_block(self):
        content = "other:\n  impostor:\njobs:\n  actual:\n    nested:\nother2:\n  wrong:\n"
        self.assertEqual(workflow_jobs(content), {"actual"})

    def test_job_keys_are_found_at_any_indent(self):
        content = ("---\nname: Fixture\njobs:  # explicit mapping\n"
                   "    native:\n        steps:\n            - run: cc test.c\n"
                   "    host:\n        runs-on: ubuntu\n")
        self.assertEqual(workflow_jobs(content), {"native", "host"})
        self.assertIn("cc test.c", job_body(content, "native"))
        self.assertNotIn("cc test.c", job_body(content, "host"))
        with self.assertRaisesRegex(ValueError, "unknown workflow job"):
            job_body(content, "retired")

    def test_job_must_name_the_referenced_evidence(self):
        self.workflow.write_text("jobs:\n  native:\n    steps:\n      - run: make all\n")
        with self.assertRaisesRegex(ValueError, "does not invoke"):
            validate_workflow_test_refs(self.root, self.link)

    def test_multiple_workflows_keep_distinct_job_identities(self):
        second = self.root / "other.yml"
        second.write_text(self.workflow.read_text())
        ref = dict(self.link["workflow_test_refs"][0], workflow="other.yml")
        self.link["workflow_test_refs"].append(ref)
        tracked = {"workflow.yml", "other.yml", "test.c"}
        self.assertEqual(validate_workflow_test_refs(self.root, self.link, tracked),
                         self.link["workflow_test_refs"])
        with self.assertRaisesRegex(ValueError, "not tracked"):
            validate_workflow_test_refs(self.root, self.link, {"workflow.yml", "test.c"})
        second.write_text("jobs:\n  different:\n")
        with self.assertRaisesRegex(ValueError, "unknown workflow job"):
            validate_workflow_test_refs(self.root, self.link, tracked)

    def test_withdrawn_workflow_keeps_the_source_anchor(self):
        self.link["workflow"] = ".github/workflows/verify.yml"
        tracked = {"test.c"}
        withdrawn = {".github/workflows/verify.yml"}
        with self.assertRaisesRegex(ValueError, "not tracked or not declared withdrawn"):
            validate_workflow_test_refs(self.root, self.link, tracked)
        self.assertEqual(validate_workflow_test_refs(self.root, self.link, tracked, withdrawn),
                         self.link["workflow_test_refs"])
        (self.root / "test.c").write_text("int test(void) { return 0; }\n")
        with self.assertRaisesRegex(ValueError, "missing or ambiguous"):
            validate_workflow_test_refs(self.root, self.link, tracked, withdrawn)

    def test_workflow_step_anchor_may_live_in_the_workflow(self):
        self.link["workflow"] = ".github/workflows/verify.yml"
        self.link["workflow_test_refs"] = [
            {"job": "verify", "test_path": ".github/workflows/verify.yml",
             "selector": "isolated read-only inspection", "scope": "workflow step"}]
        tracked, withdrawn = {"test.c"}, {".github/workflows/verify.yml"}
        self.assertEqual(validate_workflow_test_refs(self.root, self.link, tracked, withdrawn),
                         self.link["workflow_test_refs"])
        self.link["workflow_test_refs"][0]["test_path"] = "other.c"
        with self.assertRaisesRegex(ValueError, "outside linked test files"):
            validate_workflow_test_refs(self.root, self.link, tracked, withdrawn)

    def test_explicit_default_duplicate_and_outside_path_refused(self):
        ref = dict(self.link["workflow_test_refs"][0], workflow="workflow.yml")
        self.link["workflow_test_refs"].append(ref)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            validate_workflow_test_refs(self.root, self.link)
        for path in ("../workflow.yml", "/workflow.yml", "./workflow.yml"):
            self.link["workflow_test_refs"][1]["workflow"] = path
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "invalid workflow path"):
                validate_workflow_test_refs(self.root, self.link)
