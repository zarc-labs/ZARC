"""Every verification report must be pinned, and the pin check must actually bite."""
# SPDX-License-Identifier: Apache-2.0
import contextlib
import io
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from unittest.mock import patch

from engineering.tooling.verification.check_verification_commit_pins import (
    CHURN_PINS,
    EXEMPTIONS,
    PIN_MARKER,
    STATED_MARKER,
    churn_pin_debt,
    history_available,
    last_edited,
    main,
    pin_of,
    pins_that_postdate_the_report,
    reports,
    self_certifying_details,
    sense_conflicts,
    senses_of,
    stale_exemptions,
    undetermined_last_edits,
    unpinned,
)

REPO = Path(__file__).resolve().parents[1]


def staged(reports_written):
    """A minimal repository-shaped tree: docs/verification plus the named reports.

    Every generator-owned exempt path is always present, because an exemption whose
    file has gone is itself a failure and the cases below are about pins. Seeding them
    from EXEMPTIONS rather than by name is what keeps a third exemption from turning
    every pin fixture red at once.
    """
    directory = tempfile.TemporaryDirectory()
    root = Path(directory.name)
    (root / "docs" / "verification").mkdir(parents=True)
    staged_map = {relative: "# Seeded exempt report\n\nGenerated.\n" for relative in EXEMPTIONS}
    for relative, body in {**staged_map, **reports_written}.items():
        target = (root / relative) if relative in EXEMPTIONS else (
            root / "docs" / "verification" / relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")
    return root, directory


def git(root, *arguments):
    return subprocess.run(["git", *arguments], cwd=str(root), check=True, capture_output=True,
                          text=True).stdout.strip()


def committed(reports_written):
    """A real one-commit-history repository, so revision questions have real answers.

    The check distinguishes a stated-at revision from the commit that last edited a
    report, and both answers need history: a bare temporary directory cannot show the
    difference between a pin that is unreachable and a checkout that never fetched it.
    """
    directory = tempfile.TemporaryDirectory()
    root = Path(os.path.realpath(directory.name))
    git(root, "init", "-q", "--initial-branch=main")
    for name, value in (("user.name", "DELEGATED_AGENT"), ("user.email", "delegated-agent@localhost")):
        git(root, "config", name, value)
    (root / "docs" / "verification").mkdir(parents=True)
    for exempt in EXEMPTIONS:
        target = root / exempt
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("# map\n", encoding="utf-8")
    (root / "base.md").write_text("base\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    base = git(root, "rev-parse", "HEAD")
    for relative, body in reports_written.items():
        target = root / "docs" / "verification" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        # {base} is substituted so a report can state a revision that really precedes it.
        target.write_text(body.replace("{base}", base), encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "add reports")
    return directory, root, base, git(root, "rev-parse", "HEAD")


class VerificationCommitPinTests(unittest.TestCase):
    def test_the_repository_as_committed_passes_the_check(self):
        self.assertEqual(main(["--root", str(REPO)]), 0)

    def test_a_new_unpinned_report_fails_the_check_and_is_named(self):
        root, directory = staged({"new-findings.md": "# New findings\n\nAll good.\n"})
        self.addCleanup(directory.cleanup)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = main(["--root", str(root)])
        self.assertEqual(status, 1)
        self.assertIn("unpinned report: docs/verification/new-findings.md", err.getvalue())

    def test_the_same_report_passes_once_it_is_pinned(self):
        root, directory = staged({"new-findings.md": "# New findings\n\n" +
                                  PIN_MARKER + "a" * 40 + "\n"})
        self.addCleanup(directory.cleanup)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--root", str(root)]), 0)
        self.assertEqual(pin_of(root / "docs" / "verification" / "new-findings.md"), "a" * 40)

    def test_a_short_or_malformed_marker_is_not_a_pin(self):
        for marker in ("Commit pin: abc123", "Commit pin: " + "g" * 40,
                       "Commit-pin: " + "a" * 40, "revision " + "a" * 40 + " mentioned"):
            with self.subTest(marker=marker):
                root, directory = staged({"one.md": "# One\n\n" + marker + "\n"})
                self.addCleanup(directory.cleanup)
                self.assertEqual(unpinned(root), ["docs/verification/one.md"])

    def test_a_pin_may_be_anywhere_in_the_report_but_a_bare_hash_does_not_count(self):
        # The 12 previously "pinned" reports quoted ids inline; the marker is what the
        # check requires, so an inline id alone is still an unpinned report.
        root, directory = staged({"inline.md": "# Inline\n\n" + "b" * 40 + "\n"})
        self.addCleanup(directory.cleanup)
        self.assertEqual(unpinned(root), ["docs/verification/inline.md"])

    def test_every_exempt_report_is_generator_owned_and_the_paths_are_exact(self):
        # The list is exact rather than pattern-matched, so an exemption can only arrive with a
        # named generator and a named file. Two of the three are digest-sealed package members:
        # writing a marker into them fails the retained package's own integrity verdict, which is
        # measured in docs/verification/demo-run-7.0.0-2027-01-01/sealed-package-pins-2027-01-01.md.
        self.assertEqual(sorted(EXEMPTIONS), sorted([
            "docs/verification/test-command-map.md",
            "docs/verification/demo-run-7.0.0-2027-01-01/artifacts/h0-package/README.md",
            "docs/verification/demo-run-7.0.0-2027-01-01/artifacts/h0/package/README.md",
        ]))
        for path, generator in EXEMPTIONS.items():
            self.assertRegex(generator, r"[A-Za-z_][A-Za-z0-9_.]*",
                             "an exemption must name the module that generates it: " + path)
        self.assertEqual(sum(1 for g in EXEMPTIONS.values() if "local_exchange.package" in g), 2,
                         "only the two sealed package READMEs may borrow the sealing basis")
        root, directory = staged({"subdir/deep.md": "# Deep\n\nx\n"})
        self.addCleanup(directory.cleanup)
        # Nesting is covered: a report in a subdirectory is still a report.
        self.assertEqual(unpinned(root), ["docs/verification/subdir/deep.md"])

    def test_an_exemption_that_no_longer_names_a_file_is_a_failure(self):
        directory = tempfile.TemporaryDirectory()
        root = Path(directory.name)
        (root / "docs" / "verification").mkdir(parents=True)
        (root / "docs" / "verification" / "a.md").write_text(
            "# A\n\n" + PIN_MARKER + "c" * 40 + "\n", encoding="utf-8")
        self.addCleanup(directory.cleanup)
        self.assertEqual(sorted(stale_exemptions(root)), sorted(EXEMPTIONS))
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(main(["--root", str(root)]), 1)
        self.assertIn("exemption without a file", err.getvalue())

    def test_resolve_rejects_a_pin_that_is_not_a_commit_object(self):
        directory, root, _base, _tip = committed({"a.md": "# A\n\n" + PIN_MARKER + "f" * 40 + "\n"})
        self.addCleanup(directory.cleanup)
        self.assertIsNone(history_available(root))
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(main(["--root", str(root)]), 1, "resolution is on by default")
        self.assertIn("pin that is not a commit: docs/verification/a.md", err.getvalue())
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["--root", str(root), "--resolve"]), 1)

    def test_a_root_without_history_states_the_limitation_instead_of_calling_it_clean(self):
        # The same bogus pin in a bare directory must not be reported as a broken pin nor
        # as a passed resolution: the checkout simply cannot answer.
        root, directory = staged({"a.md": "# A\n\n" + PIN_MARKER + "f" * 40 + "\n"})
        self.addCleanup(directory.cleanup)
        reason = history_available(root)
        self.assertIsNotNone(reason, "a bare temporary directory has no history to ask")
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            status = main(["--root", str(root)])
        self.assertEqual(status, 0)
        self.assertIn("pin resolution and revision derivation NOT RUN: " + reason,
                      out.getvalue())

    def test_the_explicit_stated_at_marker_is_a_pin_and_names_the_first_sense(self):
        root, directory = staged({"a.md": "# A\n\n" + STATED_MARKER + "a" * 40 + "\n"})
        self.addCleanup(directory.cleanup)
        self.assertEqual(pin_of(root / "docs" / "verification" / "a.md"), "a" * 40)
        self.assertEqual(unpinned(root), [])
        self.assertEqual(senses_of(root / "docs" / "verification" / "a.md"), ("a" * 40, None))

    def test_one_report_may_not_state_the_two_senses_as_two_revisions(self):
        root, directory = staged({"a.md": "# A\n\n" + PIN_MARKER + "a" * 40 + "\n"
                                  + STATED_MARKER + "b" * 40 + "\n"})
        self.addCleanup(directory.cleanup)
        self.assertEqual(sense_conflicts(root), ["docs/verification/a.md"])
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(main(["--root", str(root)]), 1)
        self.assertIn("pin senses disagree in one report: docs/verification/a.md", err.getvalue())

    def test_a_stated_revision_must_predate_the_report_that_carries_it(self):
        directory, root, _base, tip = committed(
            {"good.md": "# Good\n\n" + STATED_MARKER + "{base}\n"})
        self.addCleanup(directory.cleanup)
        self.assertEqual(main(["--root", str(root)]), 0)
        self.assertEqual(last_edited(root)["docs/verification/good.md"], tip)
        # A branch commit that never merged is not a revision this report could describe.
        git(root, "checkout", "-q", "-b", "side")
        (root / "side.md").write_text("side\n", encoding="utf-8")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "side work")
        side = git(root, "rev-parse", "HEAD")
        git(root, "checkout", "-q", "main")
        (root / "docs" / "verification" / "good.md").write_text(
            "# Good\n\n" + STATED_MARKER + side + "\n", encoding="utf-8")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "pin a revision that never merged")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(main(["--root", str(root)]), 1)
        self.assertIn("pinned revision postdates the report itself: docs/verification/good.md",
                      err.getvalue())

    def test_a_bare_commit_pin_may_not_name_a_revision_after_its_own_last_edit(self):
        """The ancestor rule now governs the bare form too, not only the explicit one.

        Measured at this base: every one of the 28 governed reports uses the bare form, and
        the module exempted that form from every history question, so a bare pin to a commit
        on a branch that never merged -- or to a commit that did not exist when the report was
        written -- passed with nothing to say about it.
        """
        directory, root, _base, tip = committed({"a.md": "# A\n\n" + PIN_MARKER + "{base}\n"})
        self.addCleanup(directory.cleanup)
        self.assertEqual(main(["--root", str(root)]), 0)
        git(root, "checkout", "-q", "-b", "side")
        (root / "side.md").write_text("side\n", encoding="utf-8")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "side work")
        side = git(root, "rev-parse", "HEAD")
        git(root, "checkout", "-q", "main")
        (root / "docs" / "verification" / "a.md").write_text(
            "# A\n\n" + PIN_MARKER + side + "\n", encoding="utf-8")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "pin a revision that never merged")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(main(["--root", str(root)]), 1)
        self.assertIn("pinned revision postdates the report itself: docs/verification/a.md",
                      err.getvalue())

    def test_a_pin_whose_last_edit_cannot_be_derived_is_a_finding_not_a_skip(self):
        """The ancestor rule's blind spot is reported instead of being read as clean."""
        directory, root, base, _tip = committed({"a.md": "# A\n\n" + PIN_MARKER + "{base}\n"})
        self.addCleanup(directory.cleanup)
        self.assertEqual(pins_that_postdate_the_report(root), [])
        self.assertEqual(undetermined_last_edits(root), [])
        # A report on disk in no commit: git answers nothing for its last edit, so the
        # ancestry question is unaskable. That is undetermined, never satisfied.
        (root / "docs" / "verification" / "b.md").write_text(
            "# B\n\n" + PIN_MARKER + base + "\n", encoding="utf-8")
        self.assertEqual(undetermined_last_edits(root), ["docs/verification/b.md"])
        self.assertEqual(pins_that_postdate_the_report(root), [],
                         "the ancestor rule itself stays silent; the new limb carries it")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(main(["--root", str(root)]), 1)
        self.assertIn("pinned report whose last edit git cannot name: docs/verification/b.md",
                      err.getvalue())

    def test_a_republished_report_re_pinned_by_the_documented_recipe_is_caught(self):
        """The register's concrete case: a churn commit republishes, the recipe re-pins, and
        every rule this module had before the narrowing passes it.

        Sequence: the report is written pinned to a real estate revision; a later commit
        regenerates its body; a third commit sets the pin to what
        `git log -1 --format=%H -- docs/verification/a.md` returned at that moment -- the
        regeneration commit. The pin resolves, is not the report's own last edit, and is an
        ancestor-or-self of that last edit, so nothing objected: the report re-certified
        itself to a churn commit with no re-verification.
        """
        directory, root, base, _tip = committed({"a.md": "# A\n\n" + PIN_MARKER + "{base}\n"})
        self.addCleanup(directory.cleanup)
        target = root / "docs" / "verification" / "a.md"
        # (2) register churn: the report's numbers move, no one re-verifies anything.
        target.write_text("# A (republished)\n\nMeasured values changed.\n\n"
                          + PIN_MARKER + base + "\n", encoding="utf-8")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "regenerate the report")
        churn = git(root, "rev-parse", "HEAD")
        self.assertEqual(git(root, "log", "-1", "--format=%H", "--",
                             "docs/verification/a.md"), churn,
                         "the documented recipe returns the churn commit, which is the defect")
        # (3) re-pin with that recipe's answer, in a commit of its own.
        target.write_text("# A (republished)\n\nMeasured values changed.\n\n"
                          + PIN_MARKER + churn + "\n", encoding="utf-8")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "re-pin to what the recipe returned")
        repin = git(root, "rev-parse", "HEAD")
        # Every pre-existing rule passes, stated as measured facts rather than as prose.
        self.assertEqual(pin_of(target), churn)
        self.assertEqual(last_edited(root)["docs/verification/a.md"], repin)
        self.assertNotEqual(churn, repin, "the pin is not the last edit, so that rule is silent")
        self.assertEqual(unpinned(root), [])
        self.assertEqual(sense_conflicts(root), [])
        self.assertEqual(pins_that_postdate_the_report(root), [],
                         "the churn commit is an ancestor of the re-pin, so the ancestor rule "
                         "cannot see the defect either")
        self.assertEqual(self_certifying_details(root), {"docs/verification/a.md": churn},
                         "only the narrowing -- the pin names a revision of the report itself "
                         "-- separates a reconciliation pin from a churn pin")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(main(["--root", str(root)]), 1)
        self.assertIn("undeclared pin naming a revision of the report itself: "
                      "docs/verification/a.md", err.getvalue())

    def test_the_churn_ledger_is_shrink_only_in_both_directions(self):
        """A recorded debt stays recorded only while it is exactly what was measured."""
        directory, root, base, _tip = committed({"a.md": "# A\n\n" + PIN_MARKER + "{base}\n"})
        self.addCleanup(directory.cleanup)
        target = root / "docs" / "verification" / "a.md"
        churn = git(root, "rev-parse", "HEAD")  # this very commit wrote the report down
        target.write_text("# A\n\n" + PIN_MARKER + churn + "\n", encoding="utf-8")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "pin the report to the commit that wrote it")
        self.assertEqual(churn_pin_debt(root),
                         (["docs/verification/a.md"], []),
                         "an unrecorded churn pin is undeclared; the other entries name reports "
                         "this fixture has no file for, and absence is not evidence of payment")
        with patch.dict(CHURN_PINS, {"docs/verification/a.md": churn}, clear=False):
            self.assertEqual(churn_pin_debt(root), ([], []),
                             "recording the debt clears the failure")
            # Re-anchoring onto a real estate revision must force the entry to be deleted.
            target.write_text("# A\n\n" + PIN_MARKER + base + "\n", encoding="utf-8")
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "re-anchor onto the verified revision")
            undeclared, stale = churn_pin_debt(root)
            self.assertEqual(undeclared, [])
            self.assertEqual(stale, ["docs/verification/a.md"],
                             "a cleared pin leaves a stale ledger entry: the debt may only "
                             "shrink by being paid, never by reappearing elsewhere")
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(main(["--root", str(root)]), 1)
            self.assertIn("stale churn-pin ledger entry", err.getvalue())

    def test_the_committed_tree_carries_exactly_the_recorded_churn_debt_and_no_more(self):
        """The narrowing bites 26 of 30 committed reports, and the ledger says so by name.

        This is the measurement, not a waiver: every listed report pins a commit whose own
        diff rewrote that report, so none of them attests to a revision the statements were
        reconciled against. Re-anchoring them is an act of verification this lane did not
        perform, so the debt is recorded instead of hidden.

        Measured 2027-01-01: the denominator moved 28 -> 31 because the 7.0.0 demonstration
        recorded three reports under `docs/verification/demo-run-7.0.0-2027-01-01/artifacts/`
        (`h0/report.md`, `h0/package/README.md`, `h0-package/README.md`). They are pinned to
        `3405d0461864b96f803c1029a6dc201d7c90207f`, the `zarc_revision` the run executed
        against as recorded in that run's `run-manifest.json`, which is an ancestor of their
        own last edit and did not rewrite them - so they join the governed population without
        joining the churn debt, which is why 26 is unchanged while 28 is not.

        Measured again the same day, later: 31 -> 30. The two package READMEs left the governed
        population and became exemptions, not because a pin was inconvenient but because writing
        one destroys the evidence. They are sealed members (`ART-README`) of the retained
        exchange package, and annotating them made `exchange verify-package` return
        `ARTIFACT_DIGEST_MISMATCH` / `integrity: FAIL` / `verdict: FAIL` on 23 artifacts; after
        restoring the generated bytes the same command returns PASS, and `verify-archive` returns
        PASS with the embedded package verification PASS. The report beside them now carries the
        revision those two files were generated at, which is what the marker exists to convey.
        `h0/report.md` stays governed: it is not a sealed member, and its digest lag is recorded
        in `run-manifest.json`'s own `record_amendments` list.
        """
        details = self_certifying_details(REPO)
        self.assertEqual(sorted(details), sorted(CHURN_PINS),
                         "the churn-pin ledger is exact: it neither names a clean pin nor "
                         "omits an offender")
        self.assertEqual(churn_pin_debt(REPO), ([], []))
        self.assertEqual(len(details), 26)
        self.assertEqual(len(reports(REPO)) - len(EXEMPTIONS), 30)

    def test_no_churn_verdict_is_reached_where_history_cannot_be_asked(self):
        root, directory = staged({"a.md": "# A\n\n" + PIN_MARKER + "f" * 40 + "\n"})
        self.addCleanup(directory.cleanup)
        self.assertEqual(self_certifying_details(root), {})
        self.assertEqual(churn_pin_debt(root), ([], []),
                         "a bare directory must not turn 26 ledger entries into 26 failures")

    def test_the_committed_reports_state_a_revision_their_last_edit_is_not(self):
        """The false recipe, kept as a measured fact rather than restated in prose.

        The module used to tell a reader to obtain a pin with
        `git log -1 --format=%H -- <report>`. Over the committed tree that recipe returns
        a different id than the file carries for every report, which is the exact
        conflation this check now refuses to document as the convention.
        """
        edits = last_edited(REPO)
        self.assertGreaterEqual(len(edits), 25, "derivation did not run over the committed tree")
        self.assertIsNone(history_available(REPO), "the checkout under test must have history")
        for path in reports(REPO):
            relative = path.relative_to(REPO).as_posix()
            if relative in EXEMPTIONS:
                continue
            pin = pin_of(path)
            with self.subTest(report=relative):
                self.assertNotEqual(pin, edits.get(relative),
                                    "a pin equal to the last edit certifies the churn, not a check")

    def test_the_admitted_ci_leg_fetches_history_so_the_gate_can_adjudicate(self):
        """The leg that runs this gate must hand it a checkout that can answer history.

        Measured 2026-12-25: `verify-offline-review-gates.yml` ran this leg from
        `actions/checkout`'s default depth of one commit, so `history_available` reported
        "shallow checkout: unfetched history is indistinguishable from absence" and the gate
        refused to adjudicate at all - job 159833948815 of run 51700324945. The pairing this
        test recorded (a depth-1 leg plus a limitation to report) is retired by that fix: the
        leg now declares `fetch-depth: 0`. An unfetched id is still never reported as a dangling
        pin, because the guard declines to answer rather than guessing; no fixture in this module
        builds a shallow clone, so the declaration in the workflow is the only thing keeping the
        two states apart.
        """
        text = (REPO / ".github" / "workflows" / "verify-offline-review-gates.yml").read_text("utf-8")
        leg = text.split("  verify-verification-pins:", 1)
        self.assertEqual(len(leg), 2, "the pin leg moved out of the shared workflow")
        body = leg[1].split("\n  verify-", 1)[0]
        self.assertIn("check_verification_commit_pins", body)
        self.assertIn("fetch-depth: 0", body, "the leg runs a history-answering gate from a "
                                             "truncated checkout; the guard must refuse there")

    def test_the_check_sees_every_committed_report_and_exemption_is_not_a_loophole(self):
        committed = {path.relative_to(REPO).as_posix() for path in reports(REPO)}
        self.assertGreaterEqual(len(committed), 25)
        self.assertTrue(committed - set(EXEMPTIONS))
        self.assertEqual(sorted(unpinned(REPO)), [])


if __name__ == "__main__":
    unittest.main()
