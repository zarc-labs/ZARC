# FIX-REPORT — lane Z1-gates (ZARC verification tooling)

Branch `fix/zarc-gates-2026-12-29`, worktree `C:/workspace/zonal-lab/deepreview-2026-12-29/int/ZARC-gates`.
Base at lane start: `181f1891c918485b06a3ddaf92513fefdccf97a0` (live `origin/main` tip).
48 rows were briefed. Work is strictly in severity order; a row without a measured reproduction
at this tip is recorded as not reproduced rather than patched.

## Fixed

- **B1 (BLOCKER)** `structural_coverage_gate.py:97-103` + `branch_coverage_gate.py:67-73` — the
  statement/branch percentage floor could never be the reason a file fails. Measured at this tip
  before the fix: a file with `executed=[1]`, `missing=2..100` (raw coverage 1.00%) and a
  `minimum_basis_points: 10000` policy whose 99 deficits all carry reviewed exclusions returns
  `measurable_lines=1, actual_basis_points=10000, reasons=[], coverage_verdict=COVERAGE_MET,
  development_verdict=PASS`. Fix: the floor is evaluated against the full measured scope
  (`len(executed|missing|excluded)`, `len(executed|missing)` for branches); the reviewed-exclusion
  subtraction is retained for the published `measurable_lines`/`actual_basis_points` report fields
  and for the `EMPTY_MEASURABLE_SCOPE` division guard, and `UNREVIEWED_DEFICITS` is unchanged.
  Tests in `tests/test_structural_coverage_gate.py` / `tests/test_branch_coverage_gate.py`
  updated to the stronger semantics plus a new case pinning the previously-dead reason.
- (pending) H1..H5, then MED rows in the order below.

## Not reproduced

- (none yet)

## Skipped

- (none yet)

## PRs

- (none yet)
