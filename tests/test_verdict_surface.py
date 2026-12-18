"""Surfacing a recorded verdict must never downgrade a FAIL, and must not block."""
# SPDX-License-Identifier: Apache-2.0
import contextlib
import io
import json
import re
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from engineering.tooling.evidence.verdict_surface import (
    annotations,
    main,
    surface,
    summary_block,
)

from tests.test_execution_evidence import REVISION, passing_record, record


def run_main(argv):
    """Invoke the CLI without letting its published document pollute the test output."""
    buffer = io.StringIO()
    errors = io.StringIO()
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(errors):
        status = main(argv)
    return status, buffer.getvalue(), errors.getvalue()


class VerdictSurfaceTests(unittest.TestCase):
    def staged(self, content):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        path = root / "unit-execution.json"
        path.write_text(json.dumps(content), encoding="utf-8")
        return path, root

    def document(self, content):
        return surface(content, content["trace"]["rows"], REVISION)

    def test_a_recorded_fail_surfaces_as_fail_and_names_the_selectors(self):
        document = self.document(record("FAIL"))
        self.assertEqual(document["surfaced_verdict"], "FAIL")
        self.assertEqual(document["recomputed_verdict"], "FAIL")
        self.assertEqual(document["declared_verdict"], "FAIL")
        self.assertEqual(document["selectors_not_passing"], 1)
        self.assertEqual(document["selectors_with_failing_outcome"],
                         ["tests.test_a.Case.test_two"])
        self.assertEqual(document["acceptance"], "NOT RUN")

    def test_surfacing_refuses_to_downgrade_a_declared_pass_that_recomputes_to_fail(self):
        # A record that claims PASS while its own outcomes carry a FAIL. read_record
        # refuses it, and the surfacing layer independently refuses to report PASS.
        content = record("FAIL")
        content["development_verdict"] = "PASS"
        document = self.document(content)
        self.assertEqual(document["declared_verdict"], "PASS")
        self.assertEqual(document["recomputed_verdict"], "FAIL")
        self.assertEqual(document["surfaced_verdict"], "FAIL")
        joined = " ".join(annotations(document))
        self.assertIn("::error::", joined)
        self.assertNotIn("development_verdict=PASS", joined)

    def test_surfacing_refuses_to_downgrade_a_declared_fail_that_recomputes_to_pass(self):
        # The other direction: an honest FAIL declaration is never "improved" by a
        # friendlier recomputation, because the surfaced verdict is the worse of two.
        content = passing_record("PASS")
        content["development_verdict"] = "FAIL"
        document = self.document(content)
        self.assertEqual(document["recomputed_verdict"], "PASS")
        self.assertEqual(document["surfaced_verdict"], "FAIL")

    def test_an_unknown_declared_verdict_never_improves_the_record(self):
        for declared in (None, "", "SKIPPED", "pass"):
            with self.subTest(declared=declared):
                content = record("FAIL")
                content["development_verdict"] = declared
                content["test_outcomes"] = {"tests.test_a.Case.test_one": "PASS",
                                            "tests.test_a.Case.test_two": "PASS"}
                content["trace"]["rows"] = [
                    dict(row, execution_state="LINKED UNIT TESTS PASSED")
                    for row in content["trace"]["rows"]]
                content["trace"]["summary"] = {"LINKED UNIT TESTS PASSED": 3}
                self.assertEqual(self.document(content)["surfaced_verdict"], "FAIL")

    def test_a_passing_record_surfaces_pass_as_a_notice_not_an_error(self):
        document = self.document(passing_record("PASS"))
        self.assertEqual(document["surfaced_verdict"], "PASS")
        lines = annotations(document)
        self.assertTrue(all(not line.startswith("::error::") for line in lines))
        self.assertTrue(any(line.startswith("::notice::development_verdict=PASS")
                            for line in lines))
        self.assertIn("**PASS**", summary_block(document))

    def test_main_publishes_a_fail_verdict_and_still_exits_zero(self):
        # The whole point: the step stays non-blocking while the FAIL is published.
        path, root = self.staged(record("FAIL"))
        out = root / "development-verdict.json"
        summary = root / "summary.md"
        status, stdout, _ = run_main(["--record", str(path), "--commit", REVISION,
                                      "--output", str(out), "--summary", str(summary),
                                      "--annotations"])
        self.assertEqual(status, 0)
        published = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(published["schema"], "zarc.development-verdict/1")
        self.assertEqual(published["surfaced_verdict"], "FAIL")
        self.assertEqual(published["source_commit"], REVISION)
        self.assertEqual(published["selectors_not_passing"], 1)
        self.assertIn("**FAIL**", summary.read_text(encoding="utf-8"))
        self.assertEqual(stdout.count("::error::"), 2)

    def test_main_is_deterministic_for_one_record(self):
        path, root = self.staged(record("FAIL"))
        first, second = root / "a.json", root / "b.json"
        for out in (first, second):
            run_main(["--record", str(path), "--commit", REVISION, "--output", str(out)])
        self.assertEqual(first.read_text(encoding="utf-8"), second.read_text(encoding="utf-8"))

    def refused(self, content, commit=REVISION):
        """Run the CLI and require exit 2 with no published document."""
        path, root = self.staged(content)
        out = root / "development-verdict.json"
        status, stdout, stderr = run_main(["--record", str(path), "--commit", commit,
                                           "--output", str(out)])
        self.assertEqual(status, 2)
        self.assertIn("refused:", stderr)
        self.assertNotIn("zarc.development-verdict/1", stdout)
        self.assertFalse(out.exists())

    def test_a_refused_record_exits_two_and_publishes_nothing(self):
        trace_claim = record("FAIL")
        trace_claim["trace"]["acceptance"] = "ACCEPTED"
        contradiction = record("FAIL")
        contradiction["development_verdict"] = "PASS"
        for label, content, commit in (
                ("self-contradicting verdict", contradiction, REVISION),
                ("foreign revision", record("FAIL"), "d" * 40),
                ("claims acceptance", dict(record("FAIL"), acceptance="PASS"), REVISION),
                ("trace claims acceptance", trace_claim, REVISION)):
            with self.subTest(label=label):
                self.refused(content, commit)

    def test_a_missing_record_exits_two_and_publishes_nothing(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        out = root / "development-verdict.json"
        status, stdout, stderr = run_main(["--record", str(root / "absent.json"),
                                           "--commit", REVISION, "--output", str(out)])
        self.assertEqual(status, 2)
        self.assertIn("the recorder did not finish", stderr)
        self.assertFalse(out.exists())

    def test_the_published_document_carries_no_acceptance_claim(self):
        content = passing_record("PASS")
        self.assertEqual(surface(content, deepcopy(content["trace"]["rows"]),
                                 REVISION)["acceptance"], "NOT RUN")


class VerdictSurfaceRouteTests(unittest.TestCase):
    """The recorder workflow must publish the verdict, not only report it in prose."""

    def setUp(self):
        self.workflow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" /
                         "record-requirement-execution.yml").read_text(encoding="utf-8")

    def test_the_workflow_surfaces_the_verdict_as_a_machine_readable_document(self):
        self.assertIn("engineering.tooling.evidence.verdict_surface", self.workflow)
        self.assertIn("--output build/execution/development-verdict.json", self.workflow)
        self.assertIn("--summary \"$GITHUB_STEP_SUMMARY\"", self.workflow)
        self.assertIn("--annotations", self.workflow)
        self.assertIn("build/execution/", self.workflow)

    def test_the_workflow_still_fails_a_refused_record(self):
        self.assertIn("the execution record was refused, so no verdict could be surfaced",
                      self.workflow)

    def test_the_recorder_keeps_its_documented_non_blocking_policy(self):
        # This assertion is not here to be relaxed: the recorder stays non-blocking by
        # policy, which is precisely why the surfacing steps above must exist.
        self.assertIn("is a recorded result, not a broken run.", self.workflow)
        self.assertEqual(self.workflow.count("continue-on-error: true"), 1)

    def test_the_workflow_pins_every_action(self):
        for reference in re.findall(r"uses:\s*(\S+)", self.workflow):
            with self.subTest(action=reference):
                self.assertRegex(reference, r"@[a-f0-9]{40}$")


if __name__ == "__main__":
    unittest.main()
