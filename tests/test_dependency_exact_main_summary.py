# SPDX-License-Identifier: Apache-2.0
"""The exact-main summary validator must refuse anything short of complete, current evidence.

`docs/verification/dependency-exact-main-closure.md` requires that a selected main SHA show verdict
PASS, terminal true and every admitted gate PASS before dependency evidence is treated as closed.
That procedure had no executable form until this validator was re-homed from the file the nine-parent
octopus merge 9bad39406 (2026-12-16) dropped (`tools/verify_exact_main_summary.py`, still carried by its
parents bdee54027 and 22d112cd0, with no deletion commit anywhere under `git log --all --full-history`). The
original tests pinned the checks that existed then; these additionally pin the ones the current
producer makes possible -- the `workflow_file` mapping and the state vocabulary in
`aggregate_verification` -- because a summary that merely looks complete is the failure being guarded.

Every refusal here is exercised against a real record mutated by one field, so the gate has a
demonstrated fail path rather than a passing-by-accident one. Nothing here runs GitHub Actions or
asserts any run happened; the validator reads committed JSON.
"""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

from engineering.tooling.verification.aggregate_verification import EXPECTED, GATE_WORKFLOWS
from engineering.tooling.verification.verify_exact_main_summary import main, validate

COMMIT = "a" * 40


def record(**overrides):
    """A complete summary in the shape aggregate_verification actually emits today."""
    data = {"commit": COMMIT, "verdict": "PASS", "terminal": True, "acceptance": "NOT RUN",
            "workflows": [{"name": name, "state": "PASS", "conclusion": "success",
                           "run_id": index + 1, "attempt": 1,
                           "workflow_file": GATE_WORKFLOWS[name]}
                          for index, name in enumerate(EXPECTED)]}
    data.update(overrides)
    return data


class DependencyExactMainSummaryTests(unittest.TestCase):
    def assert_refused(self, data, fragment, commit=COMMIT):
        with self.assertRaises(ValueError) as caught:
            validate(data, commit)
        self.assertIn(fragment, str(caught.exception), f"unexpected reason: {caught.exception}")

    def test_complete_summary_is_admitted(self):
        self.assertEqual(validate(record(), COMMIT), len(EXPECTED))

    def test_the_inventory_it_checks_is_today_s(self):
        # Positive control for the sentence above: the validator reads EXPECTED/GATE_WORKFLOWS at
        # call time, so a summary built from an older, shorter inventory cannot pass.
        self.assertGreaterEqual(len(EXPECTED), 40, "the admitted inventory is unexpectedly thin")
        stale = record()
        stale["workflows"] = stale["workflows"][:-1]
        self.assert_refused(stale, "incomplete workflow inventory")

    def test_commit_binding(self):
        self.assert_refused(record(), "exact commit mismatch", commit="b" * 40)
        self.assert_refused(record(), "full 40-hex SHA", commit=COMMIT[:12])
        self.assert_refused(record(), "full 40-hex SHA", commit="A" * 40)

    def test_missing_stale_or_failed_summary(self):
        for change in ({"verdict": "FAIL"}, {"verdict": "INCOMPLETE"}, {"terminal": False},
                      {"workflows": []}, {"acceptance": "RUN"}, {"acceptance": None},
                      {"api_error": "HTTP 502"}):
            with self.subTest(change=change):
                self.assert_refused(record(**change), "")

    def test_undecorated_summary_types_are_refused(self):
        # A summary is JSON from a person or a script, so every shape a reader might paste is refused
        # with a reason rather than an AttributeError.
        for bad in (None, [], "PASS", 7):
            with self.subTest(summary=bad):
                self.assert_refused(bad, "is not a JSON object")
        self.assert_refused({}, "exact commit mismatch")
        for bad in ({"workflows": {}}, {"workflows": [None]}, {"workflows": [{"name": EXPECTED[0]}]}):
            with self.subTest(summary=bad):
                self.assert_refused({**record(), **bad}, "")

    def test_rows_that_are_not_success(self):
        for state in ("FAIL", "RUNNING", "MISSING", "INCOMPLETE"):
            row = record()["workflows"][0] | {"state": state}
            self.assert_refused({**record(), "workflows": [row] + record()["workflows"][1:]},
                                "invalid workflow success evidence")
        for conclusion in ("cancelled", "skipped", None, "success "):
            row = record()["workflows"][0] | {"conclusion": conclusion}
            self.assert_refused({**record(), "workflows": [row] + record()["workflows"][1:]},
                                "invalid workflow success evidence")

    def test_invented_or_corrupt_identifiers_are_refused(self):
        for run_id in (0, -1, "1", True, None, 1.0):
            row = record()["workflows"][0] | {"run_id": run_id}
            self.assert_refused({**record(), "workflows": [row] + record()["workflows"][1:]},
                                "invalid workflow success evidence")
        for attempt in (0, True, "2", None):
            row = record()["workflows"][0] | {"attempt": attempt}
            self.assert_refused({**record(), "workflows": [row] + record()["workflows"][1:]},
                                "invalid workflow success evidence")
        duplicate = record()
        duplicate["workflows"][1]["run_id"] = duplicate["workflows"][0]["run_id"]
        self.assert_refused(duplicate, "duplicate workflow run ID")
        unknown = record()
        unknown["workflows"][0]["state"] = "STALE"
        self.assert_refused(unknown, "unrecognised state")

    def test_inventory_membership(self):
        renamed = record()
        renamed["workflows"][0]["name"] = "Verify a gate that does not exist"
        self.assert_refused(renamed, "unexpected workflow inventory")
        repeated = record()
        repeated["workflows"][1]["name"] = repeated["workflows"][0]["name"]
        self.assert_refused(repeated, "unexpected workflow inventory")

    def test_gate_wiring_drift_is_refused(self):
        # A summary assembled before a gate moved between workflow files must not close evidence for
        # today's trunk. This is the check the pre-withdrawal version could not make.
        moved = record()
        moved["workflows"][0]["workflow_file"] = "some-other-gate.yml"
        self.assert_refused(moved, "different revision's gate wiring")
        absent = record()
        del absent["workflows"][0]["workflow_file"]
        self.assert_refused(absent, "does not match the current mapping")


class ExactMainSummaryCliTests(unittest.TestCase):
    def run_main(self, payload, commit=COMMIT, extra=None):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "summary.json"
            path.write_text(payload if isinstance(payload, str) else json.dumps(payload),
                            encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = main([str(path), "--commit", commit, *(extra or [])])
            return code, out.getvalue(), err.getvalue()

    def test_exit_zero_reports_the_digest_and_the_limit(self):
        code, out, err = self.run_main(record())
        self.assertEqual((code, err.strip()), (0, ""))
        self.assertIn("Exact-main development verification evidence present:", out)
        self.assertIn("Product acceptance NOT RUN", out)
        self.assertRegex(out, r"present: [0-9a-f]{64}\n", "a sha256 of the summary was printed")

    def test_refusal_exits_one_with_a_reason_not_a_traceback(self):
        code, out, err = self.run_main(record(verdict="INCOMPLETE"))
        self.assertEqual((code, out), (1, ""))
        self.assertIn("exact-main verification evidence refused", err)
        self.assertNotIn("Traceback", err)

    def test_unreadable_input_exits_one(self):
        for payload in ("not json", ""):
            with self.subTest(payload=payload):
                code, out, err = self.run_main(payload)
                self.assertEqual((code, out), (1, ""))
                self.assertIn("unreadable", err)

    def test_the_commit_flag_is_required(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "summary.json"
            path.write_text(json.dumps(record()), encoding="utf-8")
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
                main([str(path)])
            self.assertNotEqual(caught.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
