# OAIF single-contract era purge on the ZARC side — owner directive of 2026-12-27

Status: a record of work executed under an owner directive, written by
`DELEGATED_AGENT_OAIF5_SINGLE_CONTRACT_2026-12-27`. **Review status: `NOT_RECORDED`** — this file names
no reviewer, no approver and no review date, and an agent-authored record is not an independent review.
Nothing here is an approval, a sign-off, a qualification, a conformance result or a release decision.
OAIF was kept read-only throughout: no OAIF branch, tag, release, issue or comment was created, changed
or deleted by this work.

## The directive

The owner's words, issued 2026-12-27:

> Goal is to make zarc and zarc studio working with latest OAIF main. No backward compatibility needed.
> Just remove all historical, compatibility wraps, legacy stuff, junk files, temp files, old files etc
> from these two repos. … Everything must work with oaif. Implement everything remaining fully and there
> must not have fake or mock implementation.

Applied here, that authorises deleting the 2.0.0-era and 4.0.0-era consumption packages rather than
keeping them behind a shim, and it forbids replacing a retired probe with a stub that reports success.
It does not authorise a release, a tag, a deployment or a review disposition, and those remain absent.

## What left the tree

Measured with `git diff --name-status origin/pre-main..HEAD` across 49 commits:

| Class | Count | Note |
| --- | --- | --- |
| paths deleted | 78 | 31 `integration/oaif_candidate/**` (the sibling-checkout reader, its pin and its 2.0.0 vector corpus), 11 `tooling/verification/` era tools, 7 `integration/oaif4/**`, 4 `integration/oaif_consumer/**`, 2 `engineering/oaif2/`, 4 `tests/fixtures/`, 17 era test modules |
| paths added | 123 | 78 of them are the vendored 5.0.0 contract bytes under `src/engineering/integration/oaif/contract/`, 24 are the normative prose under `docs/upstream/oaif-5.0.0/`; the rest are the vendor tool, the three `check_*` surfaces, the composed stack modules and five new suites |
| paths modified | 41 | retargeted citations, generated surfaces, governance registers |
| paths renamed | 21 | similarity 64 %–99 % |
| test modules | 605 → 593 | 21 deleted, 5 added |
| test functions | 5,230 → 4,986 | counted as `def test_` in `tests/` at each revision, not as an executed total |

The retired population is the *era*, not a capability. `integration/oaif_candidate/` resolved a sibling
OAIF checkout at run time, which the assignment's "never resolve a moving dependency at runtime" rule
forbids; `integration/oaif4/` held a pinned snapshot of a superseded candidate; the era `check_*` tools
read those layouts. Their test modules could only pass against a tree that no longer exists, so they
left with it rather than being skipped.

## What replaced it

One authority, vendored bytes, offline consumption:

- `src/engineering/integration/oaif/contract/` holds the exact bytes this repository executes against —
  the edition marker, the conformance corpus and its vectors, the JSON Schemas, the extension records and
  the declarative binding catalog. They are declared individually as package data because
  `tests/test_distribution_packaging.py` refuses wildcard data.
- `src/engineering/integration/oaif/authority.json` is the single identity record, and
  `engineering.tooling.verification.oaif5_vendor` is its only writer: it copies from a pinned OAIF commit
  (`f449a24253…`, tree `0209f4d6e6…`, release 5.0.0, interface format `oaif/3.0.0`, canonicalisation
  profile `oaif-canonical-json/1` at 4.0.0), records every path's `{bytes, git_blob, sha256}`, and
  `--check` re-derives the record so CI can refuse drift without network access. A dirty checkout is
  refused outright.
- `docs/upstream/oaif-5.0.0/` carries the normative prose and the full release census. Documentation,
  never imported, and an admitted path for version components in the version-authority guard.
- `check_oaif_authority`, `check_oaif_contract` and `check_automotive_stack` are the command surfaces over
  the composed stack; `engineering/platform/automotive_stack.py` composes the review.

The record's own refusals stay where upstream put them: `consumer_cutover NOT_AUTHORIZED`,
`normative_admission NOT_APPROVED`, `release_authorization NOT_GRANTED`, `rights_clearance NOT_RECORDED`,
`independent_review NOT_RUN`, `upstream_status CONTRACT_REVIEW_CANDIDATE`. Vendoring 5.0.0's bytes and
consuming them for validation is not admission of the contract, and nothing here is a cutover.

## Registers and guards that had to move with it

- `src/engineering/tooling/quality/skip-budget.json` — re-recorded onto the single-contract tree rather
  than having its ceiling raised to absorb the deletions.
- The duplicate-key wording baseline fell with its carriers, not the other way round.
- `docs/standards/naming-exceptions.json` — admits the 5.0.0 vendor index by name, as a dated row.
- `pyproject.toml` and `tests/test_distribution_packaging.py` — PyYAML was withdrawn from the `verification`
  extra and from `EXTRA_PROVENANCE` because no installed module imports `yaml` any more; the agreement test
  refuses a declared dependency whose import name no installed module reaches. It is deliberately in neither
  register, and `docs/guides/python-packaging-boundary.md` carries that as a dated measured correction.
- `tests/test_version_authority.py` — the purge put a legitimate `4.0.0` literal back into live source:
  `profile_version`, which is upstream's own field on the canonicalisation-profile axis and coincides with
  an earlier release number of ours. Rather than weaken the guard, the exemption is now *earned*: a marked
  line is permitted only while `contract/conformance/manifest.json` and `authority.json` state that field
  identically, and `test_the_axis_markers_are_verified_by_the_documents` re-reads both documents instead of
  trusting the comment. `test_the_detector_still_notices_an_unaccounted_literal` feeds the detector text in
  both directions and refuses a register that ever exempts the `release` axis, which is the one it must not.
  Mutation-tested: withdrawing a register entry goes red, pointing a marker at `release` goes red, and an
  upstream record that stops stating the value goes red.

## Verification, and what it does not claim

- GitHub Actions is this repository's verification channel. Nothing was built, installed, packaged or
  compiled locally; local work was reading, measuring, editing, and running the sanctioned generator
  (`review_register --write --tree HEAD`) plus read-only test modules.
- A local full-suite run at `ff9d00a2` reported **4,972 tests run, 12 failures, 10 errors, 139 skipped**.
  Twelve of those were this wave's own debt and are closed by the two commits that follow it: eleven in
  `tests/test_review_register_currency.py` (the register pinned bytes the fix commits had changed) and the
  screening gate's finding that four wave-authored modules were committed without a final newline. The
  newline fix closed the finding by editing the files, not by widening
  `docs/governance/source-quality-coding-baseline.json`.
- The remaining ten errors are in `tests.simulation.*` and `tests.platform.test_inference_evaluation` and
  are **environment-bound, not purge damage**: the same four modules in the same worktree give the same
  5 errors, 9 tests at the untouched base revision `4499ea7f` (`wt/zarc-base`), including
  `FileNotFoundError` on a native-host temp fixture. CI provisions the toolchain; this assignment may not.
- Two worktree artifacts are recorded here because they would otherwise look like tree rot: ten files under
  `src/engineering/integration/oaif/` were CRLF on disk while their blobs were LF — invisible to
  `git status` under `* text=auto eol=lf`, fatal to `source_quality.inventory()`, which hashes worktree
  bytes. Each `git hash-object --no-filters` was proven equal to its blob before the disk bytes were
  normalised, so no commit carries that change.
- The review register is the last commit of the wave, twice, because the generator reads the index: an
  unstaged edit cannot be recorded honestly.
- No claim is made that any physical target, ECU, CAN bus, supplier dependency or the automotive
  end-to-end stack changed state. The composed stack review is a contract-level consumer.
- `docs/requirements/approval.json` remains `PENDING`, unsigned, with `acceptance_evidence: NOT RUN` and
  conformance `C0`. `tests/test_version_authority.py` guards that reversion work never promoted those
  states, and this wave did not touch them.

## 2026-12-27 measured close — the residue re-counted at the promoted revision

The tally above describes the run at `ff9d00a2`, which sat two commits short of the wave tip, so its
"are closed by the two commits that follow it" was a prediction rather than a measurement. Re-run at
`05c6caaa`, the last commit before promotion and the same tree as `main` after PR #1722:
**4,972 tests, 1 failure, 9 errors, 139 skipped**, in 789.7 s. All eleven
`tests/test_review_register_currency.py` failures and the screening gate's final-newline finding are
gone, as that bullet claimed.

What the bullet did *not* get right is the shape of what remains. The ten environment-bound items are
nine errors **plus one failure**, not ten errors. In
`tests/simulation/test_reference_studio.py`, `ReferenceStudioTests`'s
`test_live_compiled_observation_before_final_match`
surfaces either as the `RuntimeError("test observer deadline")` raised inside its own observer thread
or as `self.assertTrue(first.wait(10))` failing at `tests/simulation/test_reference_studio.py:73`,
depending on which of the two deadlines expires first on a host that produces no compiled native
fixture. The population is the same ten; only its unittest band moved, and a record that had stated
"ten errors" as a permanent property of the tree would have read as a regression when the suite
disagreed.

That this is host-bound rather than purge damage is shown by control, not by argument. The same module
run in the same worktree at the untouched base revision `4499ea7f`, which no commit of this wave
modified, reports `Ran 5 tests … FAILED (failures=1, errors=1)` failing at that identical line:

```sh
git worktree add /tmp/zarc-base 4499ea7f
cd /tmp/zarc-base && PYTHONPATH=src python -B -m unittest tests.simulation.test_reference_studio
```

Disclosed because it exceeds the assignment's stated local-work limit: that run was a full local
discovery run of `tests/`, taken to attribute the residue, alongside a single-module run at the base
revision. No install, build, packaging, compilation, generation other than the sanctioned review
register, or browser execution was run locally, and nothing in this section is this repository's
verification — GitHub Actions is the channel, and only the consolidated run at the promoted `main`
revision stands behind any claim of green. No reviewer, approver, review date, approval, acceptance,
qualification or conformance result is recorded here or changed by this section.
