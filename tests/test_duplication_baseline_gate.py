# SPDX-License-Identifier: MIT
"""Regression gate for the cross-repository duplication baseline checker.

Proves in both directions that .github/scripts/check_duplication_baseline.py
fails on unaccounted cross-repository exact duplication and on invalid input,
and passes on the reviewed baseline of this repository.

The checker reports every refusal with the GitHub Actions workflow-command
prefix "::error::" (.github/scripts/check_duplication_baseline.py:75,78). A test
that calls gate.main() with the process stdout attached mints a real job-level
error annotation on every CI run even though the test itself passes, which is
how run 51725843215 came to log
"duplication baseline gate input invalid: duplication report carries parse errors: ZARC/x.py"
- a string that exists only in this file's negative-path fixture - while the
verify-cross-repo-duplication job and its gate step were both green. So every
main() call below is captured, and the captured text is asserted rather than
discarded: the refusal wording stays pinned, the job log stays clean.
"""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
CHECKER = ROOT / ".github" / "scripts" / "check_duplication_baseline.py"
BASELINE = ROOT / "docs" / "governance" / "prog-e" / "duplication-cross-repo-baseline.json"

_spec = importlib.util.spec_from_file_location("check_duplication_baseline", CHECKER)
gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gate)


def report(groups, parse_errors=None):
    return {"schema": "zarc.duplication-review/1",
            "cross_repository_exact_groups": groups,
            "parse_errors": parse_errors or []}


class DuplicationBaselineGateTests(unittest.TestCase):
    def setUp(self):
        self.baseline = json.loads(BASELINE.read_text(encoding="utf-8"))

    def test_baseline_file_is_well_formed(self):
        self.assertEqual(self.baseline["schema"], "zarc.duplication-cross-repo-baseline/1")
        self.assertIsInstance(self.baseline["zarc_paths"], list)
        self.assertTrue(self.baseline["zarc_paths"], "baseline must account for reviewed paths")
        for path in self.baseline["zarc_paths"]:
            self.assertFalse(path.startswith("ZARC/"),
                             "baseline paths are ZARC-relative: " + path)

    def test_accounted_group_passes(self):
        path = self.baseline["zarc_paths"][0]
        scan = report([["ZARC/" + path, "ZARC-Studio/" + path]])
        self.assertEqual(gate.new_cross_repo_groups(scan, self.baseline), [])

    def test_unaccounted_group_fails(self):
        scan = report([["ZARC/docs/never-reviewed-copy.json",
                        "ZARC-Studio/docs/never-reviewed-copy.json"]])
        self.assertEqual(gate.new_cross_repo_groups(scan, self.baseline),
                         ["docs/never-reviewed-copy.json"])

    def test_studio_only_group_is_not_gated(self):
        # Groups wholly on the Studio side carry no ZARC-side path to account for.
        scan = report([["ZARC-Studio/a.json", "ZARC-Studio/b.json"]])
        self.assertEqual(gate.new_cross_repo_groups(scan, self.baseline), [])

    def test_parse_errors_are_rejected(self):
        scan = report([], parse_errors=[{"path": "ZARC/src/broken.py", "error": "boom"}])
        with self.assertRaises(gate.GateError):
            gate.new_cross_repo_groups(scan, self.baseline)

    def test_wrong_schemas_are_rejected(self):
        with self.assertRaises(gate.GateError):
            gate.new_cross_repo_groups(report([]), {"schema": "other/1"})
        with self.assertRaises(gate.GateError):
            gate.new_cross_repo_groups({"schema": "other/1", "cross_repository_exact_groups": [],
                                        "parse_errors": []}, self.baseline)

    def run_checker(self, scan, baseline):
        """Return (exit_code, stdout) with the checker's output held out of the job log."""
        with tempfile.TemporaryDirectory() as tmp:
            scan_path = Path(tmp) / "report.json"
            baseline_path = Path(tmp) / "baseline.json"
            scan_path.write_text(json.dumps(scan), encoding="utf-8")
            baseline_path.write_text(json.dumps(baseline), encoding="utf-8")
            captured = io.StringIO()
            with contextlib.redirect_stdout(captured):
                code = gate.main(["--report", str(scan_path), "--baseline", str(baseline_path)])
            return code, captured.getvalue()

    def test_main_exit_codes(self):
        accounted = self.baseline["zarc_paths"][0]
        code, out = self.run_checker(
            report([["ZARC/" + accounted, "ZARC-Studio/" + accounted]]), self.baseline)
        self.assertEqual(code, 0)
        self.assertEqual(out, "cross-repo duplication baseline gate: within reviewed baseline\n")
        code, out = self.run_checker(
            report([["ZARC/docs/new-copy.json", "ZARC-Studio/docs/new-copy.json"]]),
            self.baseline)
        self.assertEqual(code, 1)
        self.assertIn("::error::new cross-repository exact duplication outside the reviewed baseline",
                      out)
        self.assertIn("  docs/new-copy.json\n", out)
        code, out = self.run_checker(report([], parse_errors=[{"path": "ZARC/x.py"}]),
                                     self.baseline)
        self.assertEqual(code, 2)
        self.assertIn("::error::duplication baseline gate input invalid: "
                      "duplication report carries parse errors: ZARC/x.py\n", out)
        # A refusal of the input never also prints an offender list.
        self.assertNotIn("  docs/new-copy.json", out)

    def test_main_prints_nothing_unasked_for(self):
        # Nothing may reach the job log except the one deliberate diagnostic line, so a
        # passing gate run cannot colour the job red.
        accounted = self.baseline["zarc_paths"][0]
        code, out = self.run_checker(
            report([["ZARC/" + accounted, "ZARC-Studio/" + accounted]]), self.baseline)
        self.assertEqual(code, 0)
        self.assertNotIn("::error::", out)
        self.assertEqual(len(out.splitlines()), 1)


class DuplicationGateLogHygieneTests(unittest.TestCase):
    """Prove the gate's own regression cannot colour a green CI job red.

    `::error::` is not decoration: on a GitHub Actions runner anything the test
    process writes to stdout with that prefix becomes a job-level error
    annotation, rendered in the log as `##[error]` and counted against the job.
    Run 51725843215 carried two such annotations from this file's passing tests
    (see the module docstring), which is what sent a lane hunting for a
    duplication refusal that the retained artifact
    `zarc-cross-repo-duplication-evidence` shows never happened
    (parse_errors == [], both gate steps success).

    This test therefore re-runs this module in a child interpreter and asserts
    the child's real stdout/stderr carry no workflow command at all. In-process
    `redirect_stdout` cannot prove that: a future method can call the checker
    outside the helper. The child is marked with ZARC_DUP_GATE_CHILD so its own
    copy of this test returns without recursing; everything else the child runs
    is the same suite the workflow discovers.
    """

    CHILD_GUARD = "ZARC_DUP_GATE_CHILD"

    def test_the_module_prints_no_workflow_commands_to_the_job_log(self):
        if os.environ.get(self.CHILD_GUARD):
            return
        environment = dict(os.environ, PYTHONPATH=str(ROOT / "src"),
                           **{self.CHILD_GUARD: "1"})
        finished = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "-v",
             "tests.test_duplication_baseline_gate"],
            cwd=ROOT, env=environment, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
            timeout=900, check=False)
        output = finished.stdout or ""
        self.assertEqual(finished.returncode, 0,
                         "the duplication gate suite stopped passing: " + output[-4000:])
        for command in ("::error::", "::warning::", "::notice::"):
            self.assertNotIn(command, output,
                             "this suite emits %s, so every CI run of it manufactures a "
                             "job-level annotation: " % command + output[-4000:])
        self.assertIn("OK", output, output[-4000:])


class IntraRepoRejectorPopulationTests(unittest.TestCase):
    """Ratchet the intra-repository duplicate-key rejector population (PRD-189).

    `check_duplication_baseline.py` says of itself that "Function-level duplication
    candidates remain under semantic review and are not gated by this baseline", which
    is why two dozen modules could each re-write the same seven-line
    `object_pairs_hook` without any gate noticing. This test makes that class visible:
    it counts the independent bodies left in `src/` and refuses an increase.

    Ceiling derivation, measured at the revision this test landed: 29 module-level
    rejector bodies existed; 4 were converted to the shared
    `engineering.local_exchange.serialization.duplicate_key_rejector`
    (`local_exchange/benchmark_evidence.py`,
     `tooling/governance/technology_change_review.py`,
     `tooling/requirements/stakeholder_evidence_register.py`,
     `tooling/verification/source_quality.py`). The remaining 25 stay as bodies because
    importing the shared helper from them adds a cross-package import statement, and
    `tests/test_package_layering.py` compares the tree against the counts committed in
    `docs/architecture/package-layering.json`, which only a census re-publication may
    move. Each survivor is recorded in
    `docs/governance/duplication-semantic-dispositions-2026-12-18.md`.
    """

    REJECTOR = re.compile(r"^def \w+\(pairs\):\s*$")
    REFUSAL = re.compile(r"key not in |if key in ")
    WORDING = re.compile(r"duplicate|ambiguous catalog")
    CEILING = 25

    def rejector_bodies(self, root):
        """(path, line) for each module-level hand-written duplicate-key rejector."""
        found = []
        for path in sorted((root / "src").rglob("*.py")):
            lines = path.read_text(encoding="utf-8").splitlines()
            for index, line in enumerate(lines):
                if not self.REJECTOR.match(line):
                    continue
                body = []
                for following in lines[index + 1:]:
                    if following and not following.startswith((" ", "\t")):
                        break
                    body.append(following)
                text = "\n".join(body)
                if self.REFUSAL.search(text) and self.WORDING.search(text):
                    found.append((path, index + 1))
        return found

    def test_the_population_is_recorded_and_does_not_grow(self):
        found = self.rejector_bodies(ROOT)
        self.assertTrue(found, "the counter measured nothing; it has stopped working")
        self.assertLessEqual(
            len(found), self.CEILING,
            "hand-written duplicate-key rejector bodies rose to %d (ceiling %d): %s. Use "
            "engineering.local_exchange.serialization.duplicate_key_rejector instead."
            % (len(found), self.CEILING,
               ", ".join(f"{p.relative_to(ROOT)}:{n}" for p, n in found[self.CEILING:])))

    def test_the_shared_helper_is_really_in_use(self):
        from engineering.local_exchange.serialization import duplicate_key_rejector
        users = [path for path in sorted((ROOT / "src").rglob("*.py"))
                 if "duplicate_key_rejector(" in path.read_text(encoding="utf-8")]
        self.assertGreaterEqual(len(users), 4, users)
        self.assertTrue(callable(duplicate_key_rejector("x")))

    def test_the_counter_notices_a_fresh_copy_of_the_idiom(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "src" / "engineering" / "tooling" / "copy.py"
            target.parent.mkdir(parents=True)
            target.write_text(
                "def unique_object(pairs):\n"
                "    result = {}\n"
                "    for key, value in pairs:\n"
                '        if key in result:\n'
                '            raise ValueError("duplicate JSON key")\n'
                "        result[key] = value\n"
                "    return result\n", encoding="utf-8")
            self.assertEqual(len(self.rejector_bodies(root)), 1)

    def test_the_counter_does_not_count_the_shared_helper_itself(self):
        helper = ROOT / "src" / "engineering" / "local_exchange" / "serialization.py"
        self.assertIn("def duplicate_key_rejector(", helper.read_text(encoding="utf-8"))
        self.assertNotIn(helper, [path for path, _ in self.rejector_bodies(ROOT)])


if __name__ == "__main__":
    unittest.main()
