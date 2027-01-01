"""Require every verification report to name the revision it is stated at.

A verification report that does not say which revision it describes cannot be
read later: the estate cannot tell whether a statement still holds or was true
of a tree that has since moved. The convention is one marker line near the top
of every report under `docs/verification/`:

    Commit pin: <40-character commit id>

Two different revisions can be meant by that line, and conflating them is what made
the convention self-satisfying, so they have different names here:

* the *stated-at* revision is the commit the report's statements were reconciled
  against. This is what a pin means, and it is normally an ancestor of the commit
  that writes the file down.
* the *last-edited* revision is whatever `git log -1 --format=%H -- <report>`
  returns: the commit that last touched the file. It carries no verification at all
  -- a register-churn or typo commit that republishes a report moves it, and a
  report re-pinned to that value re-certifies itself with no re-verification.

The earlier text of this module told the reader to obtain the pin with that second
command and claimed "the reader has the same value". Measured at
27994bcd6bfbc629b348055bcaeadd65d79fbc08 that was false for every report in the
tree: of the 27 non-exempt reports under `docs/verification/`, 0 carried a pin equal
to its own last-edited commit, so the documented recipe returned a different id than
the file states for 27 of 27. It is no longer the recipe, and `--show-senses` prints
both values side by side so a reader never has to guess which one a file meant.

Where the distinction has to be spelled out, the explicit marker
`Stated at revision: <40-character commit id>` is accepted in place of
`Commit pin:` and means the first sense and nothing else. The two markers in one
report may not name different ids (`sense_conflicts`).

Two history rules now apply to *both* marker forms, and neither was applied to the bare
`Commit pin:` line when this module only governed the explicit one -- which left the 28
bare pins in this repository answerable to nothing but "is it a commit object":

* a pinned revision must be an ancestor-or-self of the commit that last edited the report
  (`pins_that_postdate_the_report`): a file cannot describe a revision that did not exist
  when it was written, so a pin advanced past its own last edit, or taken from a branch
  that never merged, is refused.
* a pinned revision may not be a revision *of the document itself*
  (`self_certifying_pins`): if the pinned commit's own diff rewrote that report, the id names
  a document edit rather than the estate the statements describe. This is the
  shape the old recipe produced -- `git log -1 --format=%H -- <report>` run after a
  register-churn commit republished a report yields exactly such an id, so the report
  re-certified itself with no re-verification, and no rule then objected.

Exemptions are generator-owned files only, listed below with the generator
named, and are deliberately exact paths rather than patterns: a new report is
never exempt, so the check fails on an unpinned addition by construction.

Measured at this base, 26 of the 28 governed reports pin a commit that rewrote the report
itself, so their pins are churn-derived and attest nothing about the estate. Those 26 are
carried in `CHURN_PINS` as a shrink-only debt ledger keyed on the exact pinned id: a new
churn-derived pin fails as `undeclared`, and a listed entry fails as `stale` the moment its
pin moves -- including when it moves to a genuine estate revision, which is the fix and is
recorded by deleting the entry. The ledger makes the debt count visible on every run rather
than letting it hide behind a green exit code; it does not certify any listed report.

`--resolve` requires each pinned id to name a commit object. Resolution is now on
by default rather than opt-in, and says so when it cannot run: a shallow checkout
genuinely cannot tell an absent object from an unfetched one, so there the tool
prints `pin resolution NOT RUN: <reason>` instead of reporting absence as a defect
or pretending the assurance was obtained. The admitted `verify-verification-pins`
job is NOT such a checkout: it declares `fetch-depth: 0`
(`.github/workflows/verify-offline-review-gates.yml`, and
`tests/test_verification_commit_pins.py` fails the leg if that declaration is
dropped), which is exactly why these limbs refuse rather than skip -- on a
depth-1 checkout `unresolvable`, `pins_that_postdate_the_report` and
`self_certifying_details` would have nothing to stand on. An earlier sentence here
claimed the job checked out at the default depth of one commit, which the
declaration and its test both contradict. `--show-senses` prints, per report, the pinned
revision beside the derived last-edited revision, which is the distinction a reader
needs and the recipe this module used to conflate.

Run:  python -m engineering.tooling.verification.check_verification_commit_pins
"""
# SPDX-License-Identifier: MIT
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

from engineering.tooling import run_bounded

REPORT_GLOB = "docs/verification/**/*.md"
PIN_MARKER = "Commit pin: "
STATED_MARKER = "Stated at revision: "
PIN_PATTERN = re.compile(r"^(?:Commit pin|Stated at revision): ([0-9a-f]{40})$", re.MULTILINE)
STATED_PATTERN = re.compile(r"^Stated at revision: ([0-9a-f]{40})$", re.MULTILINE)
COMMITTED_PATTERN = re.compile(r"^Commit pin: ([0-9a-f]{40})$", re.MULTILINE)
EXEMPTIONS = {
    # Generated by engineering.tooling.verification.generate_test_command_map; the
    # map is re-derived from the CI definitions on every regeneration, so a hand
    # written pin would be stale the moment the generator ran.
    "docs/verification/test-command-map.md": "engineering.tooling.verification."
                                             "generate_test_command_map",
    # Written by `write_text(package / "README.md", ...)` in
    # src/engineering/local_exchange/package.py:108 and sealed as artifact `ART-README` at
    # :292, so the digest of these two retained copies is carried in the package manifest and
    # re-checked by `exchange verify-package` / `verify-archive`. A pin line here is not merely
    # redundant, it is impossible: annotating a sealed member changes its bytes and fails the
    # package's own integrity verdict. Measured 2027-01-01 -- adding a `Commit pin:` line to
    # `artifacts/h0-package/README.md` turned `verify-package` to `ARTIFACT_DIGEST_MISMATCH` /
    # `integrity: FAIL` / `verdict: FAIL` on 23 artifacts, and the retained archive verified the
    # same way until the line was removed. The revision these reports describe is stated beside
    # them, not inside them, at
    # docs/verification/demo-run-7.0.0-2027-01-01/sealed-package-pins-2027-01-01.md.
    "docs/verification/demo-run-7.0.0-2027-01-01/artifacts/h0-package/README.md":
        "engineering.local_exchange.package",
    "docs/verification/demo-run-7.0.0-2027-01-01/artifacts/h0/package/README.md":
        "engineering.local_exchange.package",
}


# Reports measured at 5bb8aab0c5f5f17c10d768faec03ca9a0db5c258 whose pin names a commit
# that rewrote that very report -- a revision of the document, so it certifies the churn
# rather than a re-verification of the estate. This is a DEBT LEDGER, not an exemption: an
# entry states the exact pinned id it was measured with, and the gate refuses (a) any
# self-certifying pin that is not listed here, and (b) any listed entry whose pin has
# changed or been re-anchored onto an estate revision without the entry being removed.
# Clearing an entry means re-anchoring the report to the revision its statements were
# actually reconciled against -- an act of verification this tool cannot perform for anyone.
CHURN_PINS = {
    "docs/verification/ai-development-provenance.md":
        "df7c263b2b9034be57f1f8bad57f4ca33c3ba74a",
    "docs/verification/configuration-control.md":
        "5e538bcd89f843032e769d6393970c5ccd86c764",
    "docs/verification/dependency-advisory-closure.md":
        "29ec433b892f657f3f865c4dc6bb74001ece45bf",
    "docs/verification/dependency-commonapi-qualification.md":
        "55821f99247c9e9e3dbb686fc04902bf07b98c51",
    "docs/verification/dependency-distribution-closure.md":
        "ef61368c647b05075d59f55e043d1385710bee16",
    "docs/verification/dependency-exact-main-closure.md":
        "99cb41ff366c28eea904e7363a5bca462bcebe28",
    "docs/verification/dependency-host-qualification.md":
        "4901739122056f927c277952557492c076785df6",
    "docs/verification/dependency-monitoring.md":
        "50a3a07a072a710e9459ade365c0da20dde19f0d",
    "docs/verification/emulator-evidence-scope.md":
        "c8e5fabbe92a03237879eb3819d53eeb5c8d43bd",
    "docs/verification/historical-branch-reconciliation.md":
        "6b3b249463ef4a00b271cce7094c3247745fe06d",
    "docs/verification/integration-status.md":
        "6c2d3dd931f6160e37ef81b81891b6733bc3f0a7",
    "docs/verification/lab1-physical-admission-worklist-candidate.md":
        "912b51a52f15af24af5e540eade91772566d59c6",
    "docs/verification/local-engineering/README.md":
        "d34ab17b195993e79f27b2f5023728ada35da9a2",
    "docs/verification/measurement-plan.md":
        "6c2d3dd931f6160e37ef81b81891b6733bc3f0a7",
    "docs/verification/pcb-fabrication-entry-checklist-candidate.md":
        "912b51a52f15af24af5e540eade91772566d59c6",
    "docs/verification/pcb-readiness-dossier-candidate-2026-12-13.md":
        "b3204c68a4e711501aae80460390d081e83bd84c",
    "docs/verification/physical-hil-conformance-campaign.md":
        "6c2d3dd931f6160e37ef81b81891b6733bc3f0a7",
    "docs/verification/problem-resolution.md":
        "92dba0eaac68e8d873c140f04f4947a3302a4254",
    "docs/verification/qualification-plan.md":
        "6c2d3dd931f6160e37ef81b81891b6733bc3f0a7",
    "docs/verification/realization-and-acceptance-path.md":
        "6c2d3dd931f6160e37ef81b81891b6733bc3f0a7",
    "docs/verification/release-plan.md":
        "4374ad87738c24f8216bd244f3d8a3011808c131",
    "docs/verification/review/README.md":
        "6c2d3dd931f6160e37ef81b81891b6733bc3f0a7",
    "docs/verification/review/physical-correlation.md":
        "e2039977a777337ab89313eabe991fc6edcfc6aa",
    "docs/verification/studio-paired-native.md":
        "bad60f15cbd9df39f351572857e6abbe5b1628bf",
    "docs/verification/vhl-physical-replacement-review.md":
        "20b5066efbbb26d78b63c06a6bb1343b247276dd",
    "docs/verification/voluntary-review-brief-candidate.md":
        "eb177ea9c68762d7698574c35e4423bc76861b47",
}


def reports(root):
    return sorted(path for path in root.glob(REPORT_GLOB) if path.is_file())


def checked_reports(root):
    """Every report the convention governs: a new report is never exempt."""
    return [path for path in reports(root)
            if path.relative_to(root).as_posix() not in EXEMPTIONS]


def pin_of(path):
    match = PIN_PATTERN.search(path.read_text(encoding="utf-8", errors="replace"))
    return match.group(1) if match else None


def senses_of(path):
    """The revisions each marker form states, so a report cannot mean two things."""
    text = path.read_text(encoding="utf-8", errors="replace")
    stated = STATED_PATTERN.search(text)
    committed = COMMITTED_PATTERN.search(text)
    return (stated.group(1) if stated else None, committed.group(1) if committed else None)


def unpinned(root):
    """Reports that carry no resolvable commit pin marker."""
    missing = []
    for path in reports(root):
        relative = path.relative_to(root).as_posix()
        if relative in EXEMPTIONS:
            continue
        if pin_of(path) is None:
            missing.append(relative)
    return missing


def sense_conflicts(root):
    """Reports whose two marker forms name two different revisions."""
    conflicted = []
    for path in checked_reports(root):
        stated, committed = senses_of(path)
        if stated and committed and stated != committed:
            conflicted.append(path.relative_to(root).as_posix())
    return conflicted


def git_answer(root, *arguments):
    """Run a read-only git query, or None when this root has no history to ask."""
    try:
        run = run_bounded(["git", *arguments], cwd=root, capture_output=True, text=True)
    except (OSError, subprocess.TimeoutExpired):
        # Both shapes mean the same thing here: this root cannot answer the question, so the
        # caller falls back to the no-history path rather than reading a bound as a verdict.
        return None
    return run.stdout.strip() if run.returncode == 0 else None


def history_available(root):
    """Whether this checkout can distinguish an absent object from an unfetched one.

    Returns the reason resolution or derivation is unavailable, or None when the
    checkout can answer. A non-repository root is a real case. A shallow checkout is the
    other one, but it is not the admitted CI state: the `verify-verification-pins` job
    declares `fetch-depth: 0`, and this module's own test fails the leg if that
    declaration is dropped, so the history limbs below are exercised in CI with full
    history available.
    """
    if git_answer(root, "rev-parse", "--git-dir") is None:
        return "no git repository at this root"
    if git_answer(root, "rev-parse", "--is-shallow-repository") == "true":
        return "shallow checkout: unfetched history is indistinguishable from absence"
    return None


def last_edited(root):
    """Report path -> the commit that last edited it (the churn revision)."""
    answer = {}
    for path in checked_reports(root):
        relative = path.relative_to(root).as_posix()
        revision = git_answer(root, "log", "-1", "--format=%H", "--", relative)
        if revision:
            answer[relative] = revision
    return answer


def pinned_senses(root):
    """(report path, relative path, every id the report pins itself to).

    Both marker forms are governed by the history rules below: the explicit form states
    the reconciled-at revision, and the bare form is the one reports actually carry, so
    leaving it untested is what let a churn-derived pin pass.
    """
    for path in checked_reports(root):
        stated, committed = senses_of(path)
        yield path, path.relative_to(root).as_posix(), [
            revision for revision in (stated, committed) if revision]


def undetermined_last_edits(root):
    """Pinned reports whose own last-edit revision git cannot name.

    `pins_that_postdate_the_report` has nothing to test ancestry against in that case, so it
    has to stay silent; silence here would read as a pass. This is the module's own rule --
    an unanswered question is a finding -- applied to the derivation step rather than the
    verdict step. A report whose pin is empty never reaches it, since it has no history
    question to answer (`unpinned` already refuses it).
    """
    if history_available(root):
        return []
    edits = last_edited(root)
    return sorted({relative for _path, relative, revisions in pinned_senses(root)
                   if revisions and not edits.get(relative)})


def pins_that_postdate_the_report(root):
    """Pinned revisions that are not an ancestor-or-self of the report's own last edit.

    A report can only describe a revision that existed when it was written. The rule holds
    for either marker form; it is the reason the bare `Commit pin:` line is no longer left
    outside the history questions, since an id taken from an unmerged branch or from the
    future cannot have been reconciled against by anyone.
    """
    if history_available(root):
        return []
    edits = last_edited(root)
    ahead = []
    for _path, relative, revisions in pinned_senses(root):
        edited = edits.get(relative)
        if not edited:
            # Nothing to compare the pin against: reported by `undetermined_last_edits`,
            # never treated as satisfied here.
            continue
        for revision in revisions:
            if revision == edited:
                continue  # covered by self_certifying_pins, which is the sharper verdict
            try:
                probe = run_bounded(["git", "merge-base", "--is-ancestor", revision, edited],
                                    cwd=root, capture_output=True)
                unstated = probe.returncode != 0
            except subprocess.TimeoutExpired:
                unstated = True  # an unanswered question stays a finding, never a pass
            if unstated:
                ahead.append(relative)
    return ahead


def blob_at(root, revision, relative):
    """The report's own blob at a revision, or None where the path does not exist there."""
    answer = git_answer(root, "rev-parse", "--verify", "--quiet", f"{revision}:{relative}")
    return answer or None


def parents_of(root, revision):
    """Direct parents of a commit, so "did this commit change the document" is answerable."""
    line = git_answer(root, "rev-list", "--parents", "-n", "1", revision)
    return line.split()[1:] if line else []


def commit_edits_report(root, revision, relative):
    """Whether this commit is a revision *of the report* rather than of the estate.

    A commit edits the document when its blob for that path differs from the blob at every
    one of its parents: a merge that only transports a report is not a revision of it, and a
    revision where the path did not yet exist is not one either. `git log -1 --format=%H --
    <path>` is NOT used here because its history simplification answers "who is blamed", which
    names transport merges and so conflates the two questions again.
    """
    blob = blob_at(root, revision, relative)
    if blob is None:
        return False  # the report did not exist at that revision: nothing to edit
    parents = parents_of(root, revision)
    if not parents:
        return True  # the initial commit is where the document first appears
    return all(blob_at(root, parent, relative) != blob for parent in parents)


def resolves(root, revision):
    """Whether this checkout names a commit object by this id.

    Used only to keep the findings disjoint: an id that is no commit at all is reported by
    `unresolvable`, and a root that cannot answer history questions is refused upstream by
    `history_available`, so this is never asked where it cannot be trusted.
    """
    return git_answer(root, "rev-parse", "--verify", "--quiet", revision + "^{commit}") is not None


def churn_pin_debt(root):
    """Split the self-certifying pins into (undeclared, stale ledger entries).

    `undeclared` is a hard failure: a report cannot acquire a churn-derived pin silently.
    `stale` is a hard failure in the other direction: the ledger may only shrink, and an
    entry that no longer measures as churn-derived has either been re-anchored (so it must
    be deleted, which is the fix) or its recorded id drifted (so the claim is unverified).
    """
    if history_available(root):
        # Where the checkout cannot answer, no debt may be asserted in either direction:
        # neither an undeclared offender nor a stale ledger entry is knowable here.
        return [], []
    offenders = self_certifying_details(root)
    undeclared = sorted(set(offenders) - set(CHURN_PINS))
    # An entry whose report is gone from this root is not stale here: absence is not evidence
    # that the debt was paid. Over the repository itself the exactness of the ledger against
    # the measured offenders -- which includes every listed path -- is what the gate asserts.
    stale = sorted(entry for entry, revision in CHURN_PINS.items()
                   if (root / entry).is_file()
                   and (entry not in offenders or offenders[entry] != revision))
    return undeclared, stale


def self_certifying_details(root):
    """Report path -> the pinned id that names a revision of that report itself."""
    if history_available(root):
        return {}
    found = {}
    for _path, relative, revisions in pinned_senses(root):
        for revision in revisions:
            if not resolves(root, revision):
                continue  # belongs to `pin that is not a commit`, not to this finding
            if commit_edits_report(root, revision, relative):
                found[relative] = revision
    return found


def self_certifying_pins(root):
    """Reports pinned to a revision that is itself a change of that report's text.

    A pin claims the statements were reconciled against the estate at that revision. An id
    whose own diff rewrote the document is a revision *of the report*, obtainable from the
    report's history with `git log -1 --format=%H -- <report>`, which is precisely the value a
    regenerated report re-pins itself to when nobody re-verifies it. Such a pin attests nothing
    about the estate and is refused: a republished report has to earn a pin that predates, and
    excludes, its own republication. `CHURN_PINS` records the debt this was measured against;
    only an unrecorded one, or a ledger entry whose pin moved, fails the check.
    """
    return sorted(self_certifying_details(root))


def stale_exemptions(root):
    """Exemption entries that no longer name a file: an exemption must be earned."""
    return sorted(entry for entry in EXEMPTIONS if not (root / entry).is_file())


def unresolvable(root):
    """Pinned ids that do not name a commit object in this checkout."""
    broken = []
    for path in checked_reports(root):
        relative = path.relative_to(root).as_posix()
        revision = pin_of(path)
        if not revision:
            continue
        try:
            probe = run_bounded(["git", "cat-file", "-e", revision + "^{commit}"],
                                cwd=root, capture_output=True)
            missing = probe.returncode != 0
        except subprocess.TimeoutExpired:
            missing = True  # an unanswered question stays a finding, never a pass
        if missing:
            broken.append(relative)
    return broken


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[4])
    parser.add_argument("--resolve", action=argparse.BooleanOptionalAction, default=True,
                        help="require every pinned id to name a commit object; on by default "
                             "and skipped with a stated reason where the checkout is shallow "
                             "or is not a repository at all")
    parser.add_argument("--show-senses", action="store_true",
                        help="print each report's pinned revision beside its derived "
                             "last-edited revision, so the two senses are visible")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if not (root / "docs/verification").is_dir():
        print(f"refused: no docs/verification under {root}", file=sys.stderr)
        return 2
    missing = unpinned(root)
    expired = stale_exemptions(root)
    conflicted = sense_conflicts(root)
    ahead = pins_that_postdate_the_report(root)
    indeterminate = undetermined_last_edits(root)
    undeclared, stale_debt = churn_pin_debt(root)
    unavailable = history_available(root)
    # A pin whose id does not name a commit object is refused whenever the checkout can
    # tell absence from unfetched; where it cannot, that is stated, never counted as pass.
    broken = [] if unavailable or not args.resolve else unresolvable(root)
    print(f"verification reports examined: {len(reports(root))}, "
          f"exempt generator-owned: {len(EXEMPTIONS)}, unpinned: {len(missing)}")
    print(f"churn-derived pins recorded as unverified debt: {len(CHURN_PINS)} "
          f"(undeclared: {len(undeclared)}, stale entries: {len(stale_debt)})")
    for label, items in (("unpinned report", missing),
                         ("exemption without a file", expired),
                         ("pin that is not a commit", broken),
                         ("pin senses disagree in one report", conflicted),
                         ("pinned revision postdates the report itself", ahead),
                         ("pinned report whose last edit git cannot name", indeterminate),
                         ("undeclared pin naming a revision of the report itself", undeclared),
                         ("stale churn-pin ledger entry (re-anchor and delete, or re-measure)",
                          stale_debt)):
        for item in items:
            print(f"{label}: {item}", file=sys.stderr)
    if args.show_senses:
        edits = {} if unavailable else last_edited(root)
        for path in checked_reports(root):
            relative = path.relative_to(root).as_posix()
            stated, committed = senses_of(path)
            # The derivation a reader used to be told to run, shown against the pin so the
            # churn sense and the reconciled sense cannot be mistaken for one another.
            pin = stated or committed
            edited = ("unknown" if unavailable or not pin
                      else "yes" if commit_edits_report(root, relative=relative, revision=pin)
                      else "no")
            print(f"{relative}: stated-at={stated or '-'} commit-pin={committed or '-'} "
                  f"last-edited={edits.get(relative) or 'not derived: ' + str(unavailable)} "
                  f"pin-edits-this-report={edited}")
    if unavailable:
        print(f"pin resolution and revision derivation NOT RUN: {unavailable}")
    elif not args.resolve:
        print("pin resolution NOT RUN: --no-resolve")
    return 1 if (missing or expired or broken or conflicted or ahead or indeterminate
                 or undeclared or stale_debt) else 0


if __name__ == "__main__":
    raise SystemExit(main())
