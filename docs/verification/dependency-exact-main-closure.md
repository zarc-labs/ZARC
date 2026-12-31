# Exact-main dependency evidence closure


Commit pin: 99cb41ff366c28eea904e7363a5bca462bcebe28
Status: HOLD until the exact selected commit completes verification.

`src/engineering/tooling/verification/aggregate_verification.py` is the authority for exact-main workflow verdicts. Its former workflow `aggregate-verification.yml` was withdrawn from the tree, so no tracked automation produces that verdict today; assemble it from the Actions runs and the tool, and record the commands used. Do not equate a queued job, earlier green commit, PR run or manual run with a successful push verification for the selected main SHA.

1. Record the selected SHA and run IDs from the Actions page.
2. Retrieve the exact-main-verification artifact and confirm commit, verdict PASS, terminal true, and every expected workflow row PASS. Missing, running, cancelled and failed results do not qualify.
3. Reconcile each dependency-sensitive run's resolved package and workspace inventories, tool versions, artifact digests, test results and exclusions with that same revision.
4. Retain the summary and artifact digests with release evidence. Re-run the process after any merge or change of selected revision.

A successful aggregate is development verification, not physical acceptance or legal dependency admission. No run result is fabricated by this record. ZARC-VER-003 / ZARC-VER-021.

## Addendum, 2026-12-31 — step 2 became executable

The Commit pin and Status above are unchanged and remain HOLD: this addendum adds a check, not a verdict.

Step 2 ("confirm commit, verdict PASS, terminal true, and every expected workflow row PASS") had no
machine-checkable form in the tree. `tools/verify_exact_main_summary.py` performed it until it was dropped,
together with its test, by the nine-parent octopus merge `9bad39406` ("Preserve closed ZARC PR source
history (17-24)", 2026-12-16). Measured at that merge: exactly one of its nine parents -- `a56f556b1`,
2026-12-08T12:55:10-05:00 -- still carries both paths and the merge's own tree carries neither; the commits
that added them are the same-day siblings `bdee54027` (tool) and `22d112cd0` (test), both 2026-12-08 and both
titled "Add executable evidence admission validation"; `git log --all --full-history --diff-filter=D` returns
zero deletion commits for either path, which is what separates this from a retirement. It is the same
silent-content-loss class recorded for the ZARC-Studio `v0-workbench/` tree. Nothing re-homed the tool, so the
confirmation depended on a person reading JSON and agreeing. It is re-homed as
`src/engineering/tooling/verification/verify_exact_main_summary.py`, registered in the tool catalog under the
verification domain, and tested by `tests/test_dependency_exact_main_summary.py` -- which re-uses the
withdrawn test's path but not its content, since that file imported the flat `tools.aggregate_verification`
that no longer exists. Its 13 tests exercise every refusal by mutating one field of a complete record, and
four guards were confirmed red by disabling one condition in the validator itself: the `workflow_file`
mapping check, the verdict/terminal check, the `type(value) is int` refusal of booleans, and the duplicate
run-id check, each naming the single test that turns red:

    python -m engineering verification verify-exact-main-summary SUMMARY.json --commit <40-hex main SHA>

Against today's producer it checks more than the withdrawn file did. Besides commit equality, verdict
PASS, terminal true, `acceptance` NOT RUN, absence of `api_error`, one row per admitted gate with
positive integer run id and attempt, and no duplicate run id, it refuses a row whose `workflow_file`
no longer matches `aggregate_verification.GATE_WORKFLOWS` and a `state` outside the producer's own
vocabulary. Those two additions are what make step 4 ("re-run after any merge or change of selected
revision") mechanical: a summary assembled against an older gate wiring is refused rather than accepted
on its face.

Admitting a summary here is still development verification only. The validator does not contact
GitHub, so it cannot establish that a run id exists, that it belongs to `main`, or what its log says;
it establishes that one JSON document is complete, self-consistent, and bound to the SHA named. Product
acceptance is NOT RUN. No approval, signature, reviewer or qualification result is recorded by this
addendum, and §30 baseline states are untouched.
