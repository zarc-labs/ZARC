# E06 track report — End-to-end software verification campaign

Programme E, track E06 (plan §7.6, Wave 1 — Integration preparation)
Branch: `prog-e/e06-end-to-end-campaign`, base `8101c5bd` (origin/main)
Worktree: `C:\workspace\prog-e-wt\e06`

## 1. Audit: plan target → current state → implemented → remaining

### Plan target

The plan's ultimate acceptance journey executes the integrated lifecycle
from vehicle needs to reproducible software release (21-stage target); every
stage must support individual and integrated execution.

### Current state at base

ZARC main exposes a catalog of registered engineering checks
(`src/engineering/tooling/catalog.py`) covering requirements, architecture,
verification, dependencies, evidence, governance, pipeline, publication,
simulation and exchange capabilities, plus a unified CLI
(`python -m engineering <domain> <command>`). No end-to-end stage runner
existed; lifecycle stages spanning Studio, OAIF or unmerged B increments had
no honest representation.

### Implemented by E06

- `src/engineering/integration/e06_lifecycle_campaign.py` — stage-runner
  framework over a 19-stage frozen registry. Each stage maps to an
  executable local check (run as a real subprocess, recorded verbatim), a
  PENDING cross-repo/unmerged capability (prerequisite PR/programme named),
  or a NOT_RUN owner-gated activity (gate named). Individual (`run --stage`)
  and integrated chained (`chain`) execution modes; per-run verbatim JSON +
  markdown reports under gitignored `build/`; expected-exit deviation
  flagging; explicit `PYTHONPATH=src` per check; registry self-validation;
  refusal paths for PENDING/NOT_RUN stages and unknown keys.
- `tests/test_e06_lifecycle_campaign.py` — bounded smoke: registry
  integrity, catalog cross-resolution of every executable check, three fast
  locally executable stages run for real, refusal paths, deviation flagging,
  report round-trip, CLI list.
- `docs/governance/prog-e/e06-end-to-end-campaign.md` — campaign design,
  full stage audit table, official chained run with verbatim excerpts,
  PENDING/NOT_RUN inventories, integration items.
- `docs/governance/prog-e/e06-ownership.json` — committed first; new files
  only.

Registry totals: 19 stages — 9 EXECUTABLE_LOCAL (10 checks), 9 PENDING,
1 NOT_RUN. The plan target is 21 stages; the brief chain explicitly names
19. The two unnamed stages are recorded as a gap, not fabricated (see §4).

### Official chained run (integrated mode)

Final official run at revision `004a10466634a1a1aed5cde870c88555fda1988d`,
clean `build/`, 2026-12-16:

```
E06 campaign (integrated) at revision 004a10466634a1a1aed5cde870c88555fda1988d
Stages: 19 | executed: 9 | pending: 9 | not run: 1 | checks: 10 run, 10 match, 0 deviation, 0 timeout | duration: 22.6s
CLI exit=0
```

Full verbatim stage output recorded in
`build/e06-campaign/20261216T115614Z-30704/campaign-report.json`; key
excerpts are quoted in the campaign document. An earlier official run at
`8b140555fabeece49efe0eaaef6e42f327bb8732` (cold cache, run
`20261216T113508Z-8608`, 103.4s) produced identical check outcomes. Honest
non-pass verdicts are preserved: stage 5 configuration snapshot `HOLD`
(exit 1, expected), stage 8 host-model workflow verdict `NOT RUN` without
emulator (exit 1, expected), stage 18 traceability closure
`BLOCKED (acceptance NOT RUN)`, stages 17/16/1/6 `acceptance NOT RUN`.

### Remaining / PENDING prerequisites

- Stage 4 OAIF interface selection: E08 `prog-e/e08-release-engineering`,
  merged E01/E02 compatibility increments, exact clean OAIF + Studio
  checkouts pinned by `docs/oaif-review-pin.json`.
- Stage 7 build/artifact generation: B-track PRs #1347–#1356 + fixes
  #1343/#1344 must produce built binary artifacts.
- Stages 9–15: merged B-track runtime increments + attached emulator/native
  runtime host; stage 11 additionally requires ZARC-Studio C-track PRs
  #632–#646.
- Stage 19 reproducible software release: owner release approval + signing-key
  enrolment + two release trees.

## 2. Gate totals (verbatim)

Targeted E06 tests (final revision `004a1046…`, warm cache; first cold-cache
run: 14 passed, 10 subtests passed in 27.93s):

```
PYTHONPATH=src python -m pytest tests/test_e06_lifecycle_campaign.py
=================== 14 passed, 10 subtests passed in 5.00s ===================
```

Baseline guard (tooling layout):

```
PYTHONPATH=src python -m pytest tests/test_tooling_layout.py
================ 2 failed, 2 passed, 12 subtests passed in 58.89s ==============
```

The 2 failures are exactly the pre-existing baseline failures
(`tests/test_tooling_layout.py::test_inventory` and
`::test_no_legacy_imports_or_script_references`), caused by
`tests/test_master_task_register_updates.py` importing retired `tools.*`
modules. This track's diff against base contains only the 6 declared new
files (`git diff --name-only 8101c5bd HEAD`), none under `simulation/`,
`src/engineering/tooling/` or the pytest configuration, so the baseline is
unchanged by E06.

Full suite at final revision `004a10466634a1a1aed5cde870c88555fda1988d`,
clean tree (`PYTHONPATH=src python -m pytest tests/`):

```
FAILED tests/test_distribution_packaging.py::PackagingBoundaryTests::test_discovery_matches_the_recorded_public_surface
FAILED tests/test_package_layering.py::ReproducibilityTests::test_the_repository_checkout_satisfies_the_replacement_gate
FAILED tests/test_tooling_layout.py::ToolingLayoutTests::test_inventory - Ass...
FAILED tests/test_tooling_layout.py::ToolingLayoutTests::test_no_legacy_imports_or_script_references
===== 4 failed, 2616 passed, 134 skipped, 3 warnings in 523.32s (0:08:43) =====
```

Exit code 1. The 4 failures decompose exactly: 2 pre-existing baseline
failures + 2 deterministic owner-decision failures from the undeclared
`integration` layer (§4 item 1; each re-run standalone and reproduced on the
clean tree — not load flakes). All E06 tests pass within the suite.

Note on bare `python -m pytest` (no arguments): pytest also collects
`simulation/**/test_run.py` helper scripts, which fail at import by design
on the pristine base (7 collection errors, exit 2). `git diff 8101c5bd HEAD`
shows those paths byte-identical to base, so this is pre-existing and is not
attributed to E06; the intended full suite is `pytest tests/`.

## 3. Honest NOT RUN / PENDING gaps

- No stage result was simulated. Nothing in this track claims cross-repo
  (OAIF/Studio) or merged-B-increment behaviour.
- Stage 19 (reproducible software release) is NOT RUN: owner-gated release
  approval/signing plus absent release trees.
- Executed stages carry the tools' own honest verdicts verbatim:
  requirements approval PENDING; acceptance NOT RUN (stages 1, 6, 16, 17);
  configuration HOLD (stage 5); virtual acceptance BLOCKED and physical
  acceptance NOT RUN (stage 8); traceability closure BLOCKED (stage 18).
- Wave-1 exploration observations (recorded, not part of the official
  campaign): `architecture verify-allocation-review` exit 1 with 170
  UNREVIEWED allocation findings; `verification verify-source-syntax`
  INCOMPLETE (19 of 1063 tracked checks skipped for want of a usable
  parser); `dependencies export-python-sbom` fails with "duplicate
  installed distribution: zarc-engineering" (editable-install hazard);
  `check-oaif-governed-history` against the read-only OAIF reference main:
  "exact clean OAIF checkout required".
- The 19-vs-21 plan stage count gap is disclosed, not papered over.

## 4. Integration items

1. Programme owner: declare the `src/engineering/integration` layer on the
   committed 3.0.0 architecture surface (controlled-surface act:
   `package-layering --update` + packaging-boundary guide +
   `EXPECTED_PACKAGES`; the layering gate additionally requires `integration`
   to carry at least one measured import relationship). Until declared, the
   full suite carries 2 deterministic failures beyond baseline, each
   reproduced standalone on a clean tree:
   `tests/test_distribution_packaging.py::test_discovery_matches_the_recorded_public_surface`
   and
   `tests/test_package_layering.py::ReproducibilityTests::test_the_repository_checkout_satisfies_the_replacement_gate`.
   The sanctioned fix was validated experimentally by E06 then retracted
   (new-files-only tracks); E02 precedent applies. Programme-level: affects
   E02/E04/E06/E07.
2. Correct the stale census in `docs/guides/python-packaging-boundary.md`
   ("18 packages, 429 Python modules"): observed 454 modules at base
   `8101c5bd` (456 with E06's two modules). Folds into item 1.
3. Programme owner: provide the full plan §7.6 stage list to reconcile the
   21-vs-19 count; extend the registry only with owner-confirmed names.
4. Owner disposition of the 170 open UNREVIEWED allocation-review findings
   before stage 3 can carry a disposition-complete verdict.
5. Baseline reconciliation for the configuration snapshot HOLD (stage 5);
   the framework flags the exit-0 transition as a deviation review point.
6. B-track: usable source-syntax parser coverage (verify-source-syntax
   INCOMPLETE item).
7. Environment: clean the stale editable `zarc-engineering` install before
   SBOM export / release-tooling runs (PYTHONPATH=src hazard documented in
   COMMON.md).
8. E08 + compatibility tracks: pinned exact-clean OAIF/Studio checkouts for
   stage 4 interface-selection checks.
9. Long-running/full campaigns (beyond the ~10-minute Wave-1 bound) remain
   E07/owner scope.

## 5. Deliverables checklist

- [x] Ownership JSON committed first (`e06-ownership.json`)
- [x] Stage-runner framework + bounded smoke tests (new files only)
- [x] Campaign design document with verbatim official run record
- [x] Targeted pytest green; baseline guard unchanged; full suite recorded
- [x] LF line endings for JSON/MD (`.gitattributes` normalises to eol=lf;
      files written with explicit newline discipline)
- [x] Push + PR via `gh pr create` (base `main`); never merged