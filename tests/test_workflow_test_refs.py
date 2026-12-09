"""Non-unittest references must be exact and cannot imply execution."""
# SPDX-License-Identifier: MIT
import copy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engineering.pipeline.workflow_test_refs import validate_candidate_workflow, validate_workflow_test_refs, workflow_jobs


class WorkflowTestReferenceTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.workflow = self.root / "workflow.yml"
        self.workflow.write_text("name: Fixture\njobs:\n  native:\n    runs-on: ubuntu\n  host:\n    runs-on: ubuntu\n")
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

    def test_explicit_default_duplicate_and_outside_path_refused(self):
        ref = dict(self.link["workflow_test_refs"][0], workflow="workflow.yml")
        self.link["workflow_test_refs"].append(ref)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            validate_workflow_test_refs(self.root, self.link)
        for path in ("../workflow.yml", "/workflow.yml", "./workflow.yml"):
            self.link["workflow_test_refs"][1]["workflow"] = path
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "invalid workflow path"):
                validate_workflow_test_refs(self.root, self.link)


    def test_retired_primary_is_explicit_open_not_current_evidence(self):
        link = {"workflow": None, "retired_workflow": ".github/workflows/old.yml",
                "workflow_test_refs": [], "retired_workflow_test_refs": [self.link["workflow_test_refs"][0]]}
        validate_candidate_workflow(self.root, link, tracked=set())
        self.assertEqual(validate_workflow_test_refs(self.root, link), [])
        for bad in ({"workflow": None}, dict(link, retired_workflow="../old.yml"),
                    dict(link, workflow_test_refs=self.link["workflow_test_refs"])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_candidate_workflow(self.root, bad, tracked=set())
        with self.assertRaisesRegex(ValueError, "not tracked"):
            validate_candidate_workflow(self.root, self.link, tracked=set())
