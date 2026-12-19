# SPDX-License-Identifier: Apache-2.0
"""Regression gate for the shared cross-repo Studio pin check.

Four workflows used to re-implement the same "is the pinned Studio revision still
merged into Studio main, and how far behind is it" rule with copy-pasted shell, and
one of them drifted to a warn-only severity with different wording. The rule now
lives once in .github/scripts/verify-studio-pin.sh, so the reachability condition
and the lag tolerance cannot diverge between callers again.

The second half of the file holds the green-verdict gate (residual M30). Reaching main and being
recent are not the same thing as having been verified, and no consumer of the pin had ever
queried the Actions API, so "pin only a revision with a green Studio verdict" was prose. These
tests fix the outcome vocabulary of `.github/scripts/verify_studio_pin_green.py` — in-flight is
not verified, an empty run list is not a pass, a short SHA is a measurement failure rather than a
verdict — and hold the script's fan-out to the workflows that enforce the live pin.
"""
from importlib import util as module_util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
SCRIPT = ROOT / ".github" / "scripts" / "verify-studio-pin.sh"
GREEN_SCRIPT = ROOT / ".github" / "scripts" / "verify_studio_pin_green.py"
CALLERS = (
    "verify-offline-review-gates.yml",
    "verify-repository-inventory.yml",
    "verify-studio-journeys.yml",
    "verify-studio-paired-native.yml",
)
# The green verdict is only claimed for the live pin, so it is enforced wherever the reachability
# check is enforced. verify-studio-journeys.yml audits a frozen historical baseline and warns by
# design; requiring a green verdict there would assert that history re-verified itself.
GREEN_CALLERS = (
    "verify-offline-review-gates.yml",
    "verify-repository-inventory.yml",
    "verify-studio-paired-native.yml",
)
# Imported rather than re-derived: the exit codes are the gate contract, and a caller that maps an
# outcome onto the wrong one would reintroduce the fail-open this script removes.
_SPEC = module_util.spec_from_file_location("verify_studio_pin_green", GREEN_SCRIPT)
GREEN = module_util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(GREEN)


def run_of(run_id, status, conclusion, workflow="main-verification-pilot.yml", number=1):
    return {"id": run_id, "run_number": number, "run_attempt": 1, "status": status,
            "conclusion": conclusion, "path": ".github/workflows/" + workflow}


# Workflow topologies for the entry-point resolver, written as the shapes the real repos use rather
# than as minimal strings: the resolver parses raw YAML text, so indentation is part of the fixture.
AGGREGATOR = """name: Consolidated main verification
on:
  push:
    branches: [main]
jobs:
  audit:
    runs-on: ubuntu-latest
    uses: ./.github/workflows/audit.yml
  package:
    runs-on: ubuntu-latest
    uses: ./.github/workflows/package.yml
  required-verdict:
    needs:
      - audit
      - package
    if: always()
    runs-on: ubuntu-latest
"""
STANDALONE = """name: Generated surface drift
on:
  push:
    branches: [pre-main]
jobs:
  check:
    runs-on: ubuntu-latest
"""
CHILD = """name: %s
on:
  workflow_call:
jobs:
  run:
    runs-on: ubuntu-latest
"""

class StudioPinSharedGateTests(unittest.TestCase):
    def test_script_declares_the_supported_severities(self):
        content = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("set -euo pipefail", content)
        self.assertIn('STUDIO_MAX_BEHIND:?', content)
        self.assertIn('Severity must be error or warn', content)

    def test_every_caller_uses_the_shared_script(self):
        for name in CALLERS:
            with self.subTest(name=name):
                content = (WORKFLOWS / name).read_text(encoding="utf-8")
                self.assertIn("verify-studio-pin.sh", content)

    def test_no_workflow_reimplements_the_lag_arithmetic(self):
        inline = []
        for workflow in sorted(WORKFLOWS.glob("*.yml")):
            content = workflow.read_text(encoding="utf-8")
            if 'merge-base --is-ancestor "$STUDIO_COMMIT"' in content:
                inline.append(workflow.name)
        self.assertEqual(inline, [])

    def test_callers_state_their_severity_explicitly(self):
        severities = {}
        for name in CALLERS:
            for line in (WORKFLOWS / name).read_text(encoding="utf-8").splitlines():
                if "verify-studio-pin.sh" in line:
                    severities[name] = line.split()[-1]
        # The frozen legacy baseline must keep warning; every live pin must fail.
        self.assertEqual(severities["verify-studio-journeys.yml"], "warn")
        for name in CALLERS:
            if name != "verify-studio-journeys.yml":
                self.assertEqual(severities[name], "error", name)

    def test_the_lag_is_measured_on_an_ungrafted_tree(self):
        # 2026-12-18: three of the four callers check Studio out with actions/checkout, whose
        # default fetch-depth is 1. On such a tree the pinned commit carries a graft, so the
        # merge-base test and rev-list --count describe the shallow window instead of the
        # relation: measured against a grafted clone of the live pin, the old script printed
        # "not reachable from Studio main 48a9c8ad" while a complete clone reports the pin as
        # an ancestor 12 commits back, and the consolidated run reported the same relation as
        # "2968 commits behind". The script therefore deepens before measuring and says so out
        # loud if it cannot, rather than emitting a confident wrong number.
        content = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("rev-parse --is-shallow-repository", content)
        self.assertIn("--unshallow", content)
        self.assertIn("could not be unshallowed", content)
        self.assertLess(content.index("rev-parse --is-shallow-repository"),
                        content.index('merge-base --is-ancestor "$commit" FETCH_HEAD'),
                        "the graft must be removed before the reachability test runs")
        self.assertLess(content.index("rev-parse --is-shallow-repository"),
                        content.index('rev-list --count "$commit"..FETCH_HEAD'),
                        "the graft must be removed before the lag is counted")


class StudioPinGreenGateTests(unittest.TestCase):
    """The green claim is a measurement now, so its vocabulary is contractual."""

    def test_every_error_severity_caller_also_checks_the_verdict(self):
        for name in GREEN_CALLERS:
            with self.subTest(workflow=name):
                content = (WORKFLOWS / name).read_text(encoding="utf-8")
                self.assertIn("verify_studio_pin_green.py", content)
                self.assertIn("--mode enforce", content)
        # The frozen-baseline caller stays warn-only and must not claim a green verdict for it.
        journeys = (WORKFLOWS / "verify-studio-journeys.yml").read_text(encoding="utf-8")
        self.assertNotIn("verify_studio_pin_green.py", journeys)

    def test_the_checker_is_given_the_pinned_tree_not_a_name_guess(self):
        # Topology has to come from the tree already checked out at the pin; matching a run on a
        # workflow display name would let any workflow renamed "consolidated" satisfy the gate.
        for name in GREEN_CALLERS:
            with self.subTest(workflow=name):
                line = " ".join((WORKFLOWS / name).read_text(encoding="utf-8").split())
                self.assertIn("--studio-dir", line)
                self.assertIn('--revision "$STUDIO_COMMIT"', line)

    def test_short_and_blank_revisions_are_measurement_failures(self):
        # Measured live: head_sha=ff791807 and a well-formed but absent 40-hex SHA both return an
        # empty list, so a short pin must never reach the query stage.
        for bad in ("ff791807", "", "  ", "z" * 40, "f" * 39, "f" * 41):
            with self.subTest(revision=bad[:12] or "blank"):
                with self.assertRaises(GREEN.MeasurementError):
                    GREEN.normalize_revision(bad)
        self.assertEqual(GREEN.normalize_revision("FF791807d560bf997780f740a1fa5927b6fa16d4"),
                         "ff791807d560bf997780f740a1fa5927b6fa16d4")

    def test_in_flight_and_unrun_are_distinguishable_from_green(self):
        cases = (
            ([run_of(1, "queued", None)], "IN_FLIGHT", GREEN.EXIT_IN_FLIGHT),
            ([run_of(1, "in_progress", None)], "IN_FLIGHT", GREEN.EXIT_IN_FLIGHT),
            ([run_of(1, "completed", "skipped")], "NO_VERDICT", GREEN.EXIT_NO_VERDICT),
            ([run_of(1, "completed", "cancelled")], "NOT_GREEN", GREEN.EXIT_NOT_GREEN),
            ([run_of(1, "completed", "failure")], "NOT_GREEN", GREEN.EXIT_NOT_GREEN),
            ([], "NO_VERDICT", GREEN.EXIT_NO_VERDICT),
            ([run_of(1, "completed", "success")], "GREEN_VERIFIED", GREEN.EXIT_GREEN),
        )
        for runs, expected, code in cases:
            with self.subTest(status=runs[-1]["status"] if runs else "empty"):
                result = GREEN.classify(GREEN.select_entry_runs(runs, "main-verification-pilot.yml"))
                self.assertEqual(result["result"], expected)
                self.assertEqual(GREEN.EXIT_BY_RESULT[expected], code)
        # Five outcomes, five distinct exit codes: a report that cannot tell "not yet run" from
        # "did not pass" is the fail-open this replaces.
        self.assertEqual(len({GREEN.EXIT_BY_RESULT[name] for name in
                              ("GREEN_VERIFIED", "NOT_GREEN", "NO_VERDICT", "IN_FLIGHT",
                               "NOT_VERIFIED")}), 5)

    def test_a_green_sibling_workflow_does_not_verify_the_consolidated_run(self):
        # Real shape of the pin's run inventory: a dispatch `release-distribution` success and a
        # CodeQL success sit beside the pilot. Only the entry workflow can satisfy the gate.
        decoy = [run_of(1, "completed", "success", "release-distribution.yml"),
                 run_of(2, "completed", "success", "codeql.yml")]
        entry = GREEN.select_entry_runs(decoy, "main-verification-pilot.yml")
        self.assertEqual(entry, [])
        self.assertEqual(GREEN.classify(entry)["result"], "NO_VERDICT")

    def test_a_newer_in_flight_run_supersedes_an_older_success(self):
        runs = [run_of(7, "completed", "success", number=20),
                run_of(8, "queued", None, number=21)]
        result = GREEN.classify(GREEN.select_entry_runs(runs, "main-verification-pilot.yml"))
        self.assertEqual(result["result"], "IN_FLIGHT")
        self.assertEqual(result["superseded_green_run"], "7")

    def test_unrecognised_payload_fields_fail_closed(self):
        for status, conclusion in (("complete", "success"), ("completed", "sucess")):
            with self.subTest(status=status, conclusion=conclusion):
                runs = GREEN.select_entry_runs(
                    [run_of(1, status, conclusion)], "main-verification-pilot.yml")
                self.assertEqual(GREEN.classify(runs)["result"], "NOT_VERIFIED")

    def test_path_identity_is_matched_across_qualified_refs(self):
        # A workflow_dispatch run reports `file@refs/heads/main`; a push run reports the bare path.
        for path in ("main-verification-pilot.yml",
                     "main-verification-pilot.yml@refs/heads/main"):
            with self.subTest(path=path):
                runs = GREEN.select_entry_runs(
                    [run_of(1, "completed", "success", path)], "main-verification-pilot.yml")
                self.assertEqual(len(runs), 1)

    def test_the_pin_authority_is_read_only(self):
        # Nothing here may move a pin. The script exposes no write path, and it names the two pin
        # surfaces it deliberately does not audit, so a reader cannot mistake a pass for "every
        # recorded Studio revision is green".
        text = GREEN_SCRIPT.read_text(encoding="utf-8")
        for forbidden in ("write_text(", "open(...\"w\"", "studio_commit\"] ="):
            self.assertNotIn(forbidden, text)
        self.assertIn("frozen_baselines", text)
        self.assertIn("bound_revisions", text)
        self.assertIn("NOT_APPROVED", text)

    def test_topology_refuses_to_guess_when_the_entry_point_is_ambiguous(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "workflows"
            directory.mkdir()
            for name in ("a.yml", "b.yml"):
                (directory / name).write_text(
                    "name: %s\non:\n  push:\n    branches: [main]\njobs:\n  x:\n    runs-on: "
                    "ubuntu\n" % name, encoding="utf-8")
            with self.assertRaises(GREEN.MeasurementError):
                GREEN.resolve_consolidated_entry(directory)

    def test_an_aggregating_entry_wins_over_a_second_push_trigger(self):
        # A second push-triggered workflow that records no verdict used to make the entry point
        # non-unique, and the resolver aborted. A pin whose verdict can never be certified is not a
        # measurement of an unverified pin, it is a permanent block, so an ambiguous trigger census
        # is broken by topology (calls children and aggregates all of them on `if: always()`).
        with tempfile.TemporaryDirectory() as tmp:
            directory = self._topology(tmp, {"drift.yml": STANDALONE, "pilot.yml": AGGREGATOR})
            entry = GREEN.resolve_consolidated_entry(directory)
            self.assertEqual(entry["workflow_file"], "pilot.yml")
            self.assertEqual(entry["workflow_name"], "Consolidated main verification")
            self.assertEqual(entry["verdict_job"], "required-verdict")
            self.assertEqual(entry["child_count"], 2)
            self.assertEqual(entry["topology"], "local-tree")

    def test_an_ambiguous_census_with_no_aggregating_entry_refuses(self):
        # Tie-breaking adds a candidate rule, it does not remove the refusal: two push triggers and
        # no aggregate among them is still an unresolvable entry point, and the message has to say
        # that neither qualified rather than only listing both.
        with tempfile.TemporaryDirectory() as tmp:
            directory = self._topology(tmp, {"drift.yml": STANDALONE,
                                             "other.yml": STANDALONE.replace("drift", "other")})
            with self.assertRaises(GREEN.MeasurementError) as caught:
                GREEN.resolve_consolidated_entry(directory)
            self.assertIn("of which none", str(caught.exception))

    def test_a_unique_entry_that_calls_no_workflow_keeps_its_own_refusal(self):
        # The tie-breaker must not swallow the pre-existing messages. A lone push trigger that calls
        # nothing is not an aggregation, and reporting it as an ambiguity would send the reader to
        # the wrong file.
        with tempfile.TemporaryDirectory() as tmp:
            directory = self._topology(tmp, {"drift.yml": STANDALONE})
            with self.assertRaises(GREEN.MeasurementError) as caught:
                GREEN.resolve_consolidated_entry(directory)
            self.assertIn("calls no workflow", str(caught.exception))

    def test_a_verdict_job_that_skips_a_called_child_does_not_qualify(self):
        # Half an aggregation is not an aggregate: a job that ignores one called child cannot be the
        # record of the whole run, so it must disqualify the file rather than resolve to it.
        with tempfile.TemporaryDirectory() as tmp:
            partial = AGGREGATOR.replace("      - package\n", "")
            directory = self._topology(tmp, {"drift.yml": STANDALONE, "pilot.yml": partial})
            with self.assertRaises(GREEN.MeasurementError):
                GREEN.resolve_consolidated_entry(directory)

    def test_two_aggregating_entries_still_refuse_to_guess(self):
        # Qualification narrows ambiguity, it does not end it. Two real verdicts means two candidate
        # verdicts, and the error names both so the owner sees which two workflows must be reconciled.
        with tempfile.TemporaryDirectory() as tmp:
            second = AGGREGATOR.replace("Consolidated main verification", "Second consolidated")
            directory = self._topology(tmp, {"one.yml": AGGREGATOR, "two.yml": second})
            with self.assertRaises(GREEN.MeasurementError) as caught:
                GREEN.resolve_consolidated_entry(directory)
            message = str(caught.exception)
            for name in ("one.yml", "two.yml"):
                self.assertIn(name, message)

    def _topology(self, tmp, files):
        directory = Path(tmp) / "workflows"
        directory.mkdir()
        for name, source in files.items():
            (directory / name).write_text(source, encoding="utf-8")
        for child in ("audit.yml", "package.yml"):
            (directory / child).write_text(CHILD % child, encoding="utf-8")
        return directory
    def test_uses_forms_are_recognised_and_comments_register_nothing(self):
        # The matcher this replaced used a character class of `[\w.-]`, which excludes `/`. It
        # therefore matched no realistic reference at all, so `called` stayed empty and every
        # push-triggered workflow in the pinned tree looked uncalled.
        source = ("# uses: ./.github/workflows/commented.yml\n"
                  "    uses: ./.github/workflows/a.yml\n"
                  "    uses: owner/repo/.github/workflows/b.yml\n"
                  "    uses: ./.github/workflows/c.yml@3d3c42e5aac5ba805825da76410c181273ba90b1\n"
                  "    uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1\n")
        self.assertEqual(GREEN._uses_targets(source), {"a.yml", "b.yml", "c.yml"})

    def test_a_called_push_triggered_child_is_not_a_second_entry_point(self):
        # Studio's pilot calls the drift gate by the local path form and the drift gate carries a
        # push trigger restricted to pre-main. With the dead matcher above, both read as
        # push-triggered and uncalled, the entry point read as ambiguous, and three consolidated
        # legs failed with a measurement failure instead of a verdict.
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "workflows"
            directory.mkdir()
            (directory / "main-verification-pilot.yml").write_text(
                "name: pilot\non:\n  push:\n    branches: [main]\njobs:\n"
                "  generated-surface-drift:\n    uses: ./.github/workflows/drift.yml\n"
                "  required-verdict:\n    needs:\n      - generated-surface-drift\n"
                "    if: always()\n    runs-on: ubuntu\n", encoding="utf-8")
            (directory / "drift.yml").write_text(
                "name: drift\non:\n  push:\n    branches: [pre-main]\njobs:\n  x:\n"
                "    runs-on: ubuntu\n", encoding="utf-8")
            entry = GREEN.resolve_consolidated_entry(directory)
        self.assertEqual(entry["workflow_file"], "main-verification-pilot.yml")
        self.assertEqual(entry["child_count"], 1)
        self.assertEqual(entry["verdict_job"], "required-verdict")


if __name__ == "__main__":
    unittest.main()
