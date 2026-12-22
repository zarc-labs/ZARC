# E06 — End-to-end software verification campaign

Track: Programme E06 (plan §7.6, Wave 1 — Integration preparation)
Branch: `prog-e/e06-end-to-end-campaign` (base `8101c5bd`)
Ownership: `e06-ownership.json` (new files only; no existing file modified)

## 1. Mission and Wave-1 scope

The plan's ultimate acceptance journey executes an integrated lifecycle from
vehicle needs to a reproducible software release; every stage must support
both individual execution and the integrated workflow. Wave-1 scope is
design + infrastructure + honest partial execution: stages that depend on
ZARC-Studio, OAIF or unmerged B increments are recorded as PENDING with
named prerequisites — never simulated.

**Plan-target count gap (honest disclosure).** The plan target is 21 stages;
the E06 brief chain explicitly names 19 stages (vehicle needs →
requirements definition → architecture/interface allocation → OAIF interface
selection → ECU/platform configuration → application software development →
build/artifact generation → virtual ECU deployment → distributed runtime
execution → synchronized vehicle simulation → 3D digital twin →
network/diagnostic observations → measurement/debugging → recording/replay →
scenario regression → requirements verification → evidence generation →
engineering package exchange → reproducible software release). The registry
carries exactly those 19 named stages. Inventing names for the two unnamed
plan stages would fabricate the plan, so the gap is recorded as an
integration item instead (obtain the full plan §7.6 text from the Programme
owner). The framework constant `PLAN_STAGE_TARGET = 21` and the registry
validation keep the discrepancy visible rather than silent.

## 2. Framework design

`src/engineering/integration/e06_lifecycle_campaign.py` implements a
stage-runner over a frozen registry (`STAGES`, 19 entries). Each stage maps
to exactly one of:

| Mapping | Meaning | Runner behaviour |
| --- | --- | --- |
| `EXECUTABLE_LOCAL` | an executable local check against current ZARC capabilities | runs the registered command as a real subprocess; records stdout/stderr/exit code verbatim |
| `PENDING` | cross-repo or unmerged capability | never executed; records the named prerequisite PR/programme |
| `NOT_RUN` | owner-gated activity | never executed; records the named gate |

Execution modes:

- **Individual**: `python -m engineering.integration.e06_lifecycle_campaign run --stage <key>`
- **Integrated (chained)**: `python -m engineering.integration.e06_lifecycle_campaign chain`
  (all stages in registry order; `--only <keys>` for a bounded subset)
- `list` prints the registry.

Honesty rules implemented:

1. **Verbatim recording.** Every check's stdout/stderr and exit code are
   stored unaltered in `campaign-report.json` (and quoted in
   `campaign-report.md` under the gitignored `build/` tree). A tool that
   prints `NOT RUN`, `HOLD`, `BLOCKED` or `INCOMPLETE` keeps that verdict;
   the framework never upgrades it.
2. **Expected exits encode honest Wave-1 verdicts.** Stage 5 (configuration
   snapshot) honestly exits 1 with status `HOLD` at the Wave-1 base; stage 8
   (host-model deployment workflow) honestly exits 1 with verdict `NOT RUN`
   without an emulator. A check whose exit deviates from its expectation is
   reported as `DEVIATION` — drift surfaces instead of passing silently.
3. **PYTHONPATH=src hazard.** The runner sets `PYTHONPATH` to
   `<repo>/src:<repo>` explicitly for every check subprocess, because a stale
   `pip install -e` elsewhere can otherwise hijack `import engineering`.
4. **No controlled-document writes.** Stage outputs go only into the
   per-run work directory under gitignored `build/`; no tool in the registry
   rewrites a controlled document (the `governance wp-closure` and
   `evidence gap-analysis` tools, which do write controlled files, were
   deliberately excluded from the registry after inspection).
5. **Refusal paths.** PENDING/NOT_RUN stages are never executed (no
   subprocess is spawned); unknown stage keys are usage errors (exit 2); the
   registry validates its own invariants before any run.

## 3. Stage registry audit (plan target → current state → implemented → remaining)

| # | Stage | Mapping | Local check / prerequisite | Current verdict (verbatim, official run) |
| --- | --- | --- | --- | --- |
| 1 | vehicle-needs | EXECUTABLE_LOCAL | `requirements check-need-review docs/design/engineering-services/need-review-candidate.json` (read-only input) | exit 0; 54/54 needs reviewed; `"validation": "NOT RUN"` |
| 2 | requirements-definition | EXECUTABLE_LOCAL | `requirements verify` | exit 0; PASS 380 requirements/46 clauses/267 dispositions; Approval PENDING, acceptance NOT RUN |
| 3 | architecture-interface-allocation | EXECUTABLE_LOCAL | `architecture verify-architecture` | exit 0; PASS package consistent. Open item: `verify-allocation-review` reports 170 UNREVIEWED allocation findings at base (integration item) |
| 4 | oaif-interface-selection | PENDING | E08 (prog-e/e08-release-engineering) + merged E01/E02 compatibility increments; needs exact clean OAIF + Studio checkout pinned by `docs/oaif-review-pin.json` | Wave-1 probe of `check-oaif-governed-history` against the read-only OAIF reference main: "exact clean OAIF checkout required" |
| 5 | ecu-platform-configuration | EXECUTABLE_LOCAL | `evidence configuration-snapshot --revision <HEAD> --output <run_dir>` | exit 1 (expected): status HOLD, `approval_verified: false`, `acceptance: NOT RUN`, baseline metadata drift vs recorded commit `7b8192f8` |
| 6 | application-software-development | EXECUTABLE_LOCAL | `pipeline generate-implementation-register --out <run_dir>` | exit 0; 377 mapped / 49 unmapped requirement ids printed; acceptance NOT RUN |
| 7 | build-artifact-generation | PENDING | B-track build/native increments (PRs #1347–#1356, fixes #1343/#1344); `generate-build-manifest` / `compare-release-artifacts` need real artifact trees | no built binary artifacts exist at the Wave-1 base; none faked |
| 8 | virtual-ecu-deployment | EXECUTABLE_LOCAL | `simulation vhl-orchestrator` (host-model probe) | exit 1 (expected): "Host model workflow only. No emulator was started…"; verdict NOT RUN; 0/6 ECUs booted |
| 9 | distributed-runtime-execution | PENDING | merged B-track distributed runtime + attached emulator/native runtime host | impossible on Wave-1 tree alone |
| 10 | synchronized-vehicle-simulation | PENDING | completed VHL campaign verdict chain; `virtual-lab-campaign-verdict synchronized` needs five verdict inputs | inputs cannot exist before stages 8–9 execute on merged increments |
| 11 | digital-twin-3d | PENDING | ZARC-Studio C-track twin/viewport increments (open PRs #632–#646) | twin rendering never simulated |
| 12 | network-diagnostic-observations | PENDING | live simulation/diagnostic session on merged B runtime | diagnostic/communication modules need an executed campaign host |
| 13 | measurement-debugging | PENDING | executed-campaign measurement evidence + built executable (`execution-benchmark-report` needs `--source-commit`, `--configuration-sha256`, an executable) | follows stages 8–12 |
| 14 | recording-replay | PENDING | recorded observation session from stages 9–12 (local exchange observation replay / studio recording) | no recording exists at Wave-1 base |
| 15 | scenario-regression | PENDING | closed-loop scenario campaign verdict on merged runtime | needs baseline scenario run from stages 9–10 |
| 16 | requirements-verification | EXECUTABLE_LOCAL | `requirements generate-validation-plan --out <run_dir>` | exit 0; structural plan over 54 needs/380 requirements/426 qualification records; "no stakeholder confirmation or qualification execution" |
| 17 | evidence-generation | EXECUTABLE_LOCAL | `evidence collect-vhl-evidence --evidence-dir build --out <run_dir>` + `publication verify-publications` | exit 0; 10 campaign evidence files collected, acceptance NOT RUN; PDF publication records PASS |
| 18 | engineering-package-exchange | EXECUTABLE_LOCAL | `exchange demo` (H0-01..H0-04) | exit 0; Overall PASS; "Traceability closure: BLOCKED (acceptance NOT RUN)" recorded verbatim |
| 19 | reproducible-software-release | NOT_RUN | owner gate: formal release approval + owner signing-key enrolment (`owner-signing-key-enrollment.md`; baseline approval NOT RECORDED) + built release trees (B-track) | no release claimed or simulated |

Totals: 19 registered stages — 9 `EXECUTABLE_LOCAL` (10 checks), 9 `PENDING`,
1 `NOT_RUN`.

## 4. Official chained run (integrated mode) — verbatim record

Run 2026-12-16, worktree `C:\workspace\prog-e-wt\e06`, clean `build/` state,
final revision `004a10466634a1a1aed5cde870c88555fda1988d`:

```
E06 campaign (integrated) at revision 004a10466634a1a1aed5cde870c88555fda1988d
Stages: 19 | executed: 9 | pending: 9 | not run: 1 | checks: 10 run, 10 match, 0 deviation, 0 timeout | duration: 22.6s
CLI exit=0
```

A first official chained run at revision `8b140555fabeece49efe0eaaef6e42f327bb8732`
(run `20261216T113508Z-8608`, cold file cache) produced identical check
outcomes — 10/10 MATCH, same verdicts — in 103.4s; the final run is faster
only because of warm caches.

Reports (gitignored `build/` tree):
`build/e06-campaign/20261216T115614Z-30704/campaign-report.json` (full
verbatim output of every check) and `campaign-report.md`.

Verbatim excerpts per executed check (full text in the JSON report):

Stage 1 `need-review-candidate-audit` (exit 0, 3.44s; 1198-line JSON,
excerpt head/tail):

```
{
  "source_blobs": {
    "needs.csv": "6791f76f6362de2fc360db328b20dd532c4cab67",
    "requirements.csv": "ca1cb795f040ca570d81c2a241ca0770ec75cb7a"
  },
  "needs": 54,
  "reviewed": 54,
  ...
  "validation": "NOT RUN"
}
```

Stage 2 `requirements-baseline-verification` (exit 0, 4.13s):

```
PASS: 380 requirements, 46 clauses, 267 historical dispositions; DOCX rendering and artifact hashes match. Approval: PENDING; acceptance: NOT RUN.
Compared: every requirement record field, clause row, need, vocabulary row, data table and identifier reference in the DOCX body, header and footer. Not compared: explanatory prose, cover wording and figure content; supporting tables are only required to carry no normative text. The PDF is covered by its recorded digest, not by textual equivalence here (src/engineering/tooling/publication/verify_publications.py performs that comparison).
```

Stage 3 `architecture-package-consistency` (exit 0, 4.92s):

```
PASS: architecture package is consistent.
```

Stage 5 `configuration-snapshot-at-head` (exit 1, 5.11s; tool writes its JSON
verdict to the run directory and prints nothing):

```
status: HOLD
approval_verified: False
acceptance: NOT RUN
baseline_metadata_changed: True
selected_commit: 004a10466634a1a1aed5cde870c88555fda1988d
recorded_commit: 7b8192f8cf4b7cf7b023b6556aa6d3b1ad155d1c
historical_status: AVAILABLE
```

Stage 6 `implementation-register` (exit 0, 47.14s; one 1096-char JSON line,
head):

```
{"accepted": 0, "clauses": 46, "components": 30, "explicit_candidate_mapping": {"acceptance": "NOT RUN", "mapped": 377, "unmapped": 49, "unmapped_ids": ["ZARC-ADOPT-004", "ZARC-ADOPT-006", ...
```

Stage 8 `host-model-deployment-workflow` (exit 1, 2.12s; head/tail):

```
=== ZARC Virtual Hardware Lab - VHL-HOST-WORKFLOW ===
Host model workflow only. No emulator was started, no target instruction executed, and no guest observation was collected.
...
Workflow record: C:\workspace\prog-e-wt\e06\build\vhl-evidence.json
Virtual execution NOT RUN; full virtual acceptance BLOCKED; physical acceptance NOT RUN.
```

Stage 16 `validation-plan-generation` (exit 0, 9.57s; head):

```
{"commit": "004a10466634a1a1aed5cde870c88555fda1988d", "independently_accepted": 0, "inherited_clause_records": 46, "limitations": "Structural links a...
```

Stage 17 `vhl-evidence-manifest` (exit 0, 5.13s):

```
Evidence manifest: 10 files collected at 004a10466634a1a1aed5cde870c88555fda1988d; acceptance NOT RUN
```

Stage 17 `publication-records` (exit 0, 13.36s):

```
PASS: PDF records for 380 requirements, 46 clauses, 54 needs, 131 vocabulary entries and the approval label
Limits: typography, diagrams and other tables require separate inspection; the cover check covers the pending terminology revision only; a future approval or acceptance record requires regenerating the cover and this check.
```

Stage 18 `h0-exchange-demo` (exit 0, 8.48s):

```
H0-01 PASS (oracle match: True)
H0-02 PASS (5/5 stimuli)
H0-03 PASS (oracle match: True)
H0-04 PASS
Traceability closure: BLOCKED (acceptance NOT RUN)
Package PKG-H0-C1CE3D33D86D verification: PASS
Overall: PASS
Report: C:\workspace\prog-e-wt\e06\build\h0\report.md
```

Individual-mode probe (same final revision, run 20261216T113654Z-32028 at
`8b140555`; the framework is unchanged and the probe outcome is revision-
independent):

```
E06 campaign (individual) at revision 8b140555fabeece49efe0eaaef6e42f327bb8732
  [ 2] requirements-definition: EXECUTED - requirements-baseline-verification: exit=0 MATCH
Stages: 1 | executed: 1 | pending: 0 | not run: 0 | checks: 1 run, 1 match, 0 deviation, 0 timeout | duration: 4.8s
```

The chained run completes in ~103 s, well under the ~10-minute Wave-1 bound;
long campaigns remain E07/owner scope.

## 5. PENDING inventory (prerequisites named)

- Stage 4 (OAIF interface selection): E08 `prog-e/e08-release-engineering`;
  merged E01/E02 cross-repository compatibility increments; exact clean OAIF
  and ZARC-Studio checkouts pinned by `docs/oaif-review-pin.json`.
- Stage 7 (build/artifact generation): B-track PRs #1347–#1356 + fixes
  #1343/#1344 must produce built binary artifacts.
- Stages 9–15 (distributed runtime, synchronized simulation, twin,
  observations, measurement, recording/replay, scenario regression): merged
  B-track runtime increments plus an attached emulator/native runtime host;
  stage 11 additionally requires ZARC-Studio C-track PRs #632–#646.

## 6. NOT RUN inventory (gates named)

- Stage 19 (reproducible software release): owner-gated — formal release
  approval and owner signing-key enrolment; baseline approval state NOT
  RECORDED; `compare-release-artifacts` awaits two release trees.
- Owner-gated verdicts inside executed stages are recorded verbatim, not
  upgraded: requirements approval PENDING (stage 2), acceptance NOT RUN
  (stages 1, 6, 16, 17), traceability closure BLOCKED (stage 18), virtual
  acceptance BLOCKED / physical acceptance NOT RUN (stage 8).

## 7. Integration items

1. **Owner architecture decision — declare the `integration` layer
   (programme-level, affects E02/E04/E06/E07).** The plan-prescribed
   `src/engineering/integration/` package is undeclared in the committed
   3.0.0 architecture surface. With the package present, two deterministic
   gate failures occur and are recorded, not hidden (each re-run standalone
   before attribution per the load-flake rule):
   - `tests/test_distribution_packaging.py::PackagingBoundaryTests::test_discovery_matches_the_recorded_public_surface`
     — the discovered package set now includes `engineering.integration`,
     which the recorded surface does not.
   - `tests/test_package_layering.py::ReproducibilityTests::test_the_repository_checkout_satisfies_the_replacement_gate`
     — "committed model disagrees with the measured census; run
     `package-layering --update`".
   Declaring a new architecture layer is a controlled-surface act
   (`package-layering --update` + packaging-boundary guide +
   `EXPECTED_PACKAGES`); it is reserved to the owner for new-files-only
   tracks. The sanctioned fix was validated experimentally during this
   track (model regenerated; the layering gate additionally requires the
   `integration` package to carry at least one measured import
   relationship), then retracted: E06 leaves the declaration to the owner,
   following the E02 precedent. Until then E06's full-suite result is
   baseline 2 failures + these 2, all named.
2. **Stale module census in `docs/guides/python-packaging-boundary.md`** —
   the guide records "18 packages, 429 Python modules"; the observed
   surface count at base `8101c5bd` is already 454 (456 with the two E06
   modules). The correction folds into the owner surface decision above.
3. Obtain the full plan §7.6 text and reconcile the 21-vs-19 stage count;
   extend the registry only with owner-confirmed stage names.
4. 170 open UNREVIEWED allocation-review findings at base
   (`architecture verify-allocation-review` exit 1) — owner disposition work
   before stage 3 can carry a disposition-complete verdict.
5. Configuration baseline drift (stage 5 HOLD vs recorded commit `7b8192f8`)
   — baseline reconciliation flips the expected exit to 0; the framework
   flags that transition as a deviation review point, not a silent pass.
6. `verification verify-source-syntax` reports INCOMPLETE (1063 tracked
   syntax checks, 19 skipped for want of a usable parser) at base — parser
   coverage is a B-track/tooling item; the check was observed but not added
   to the registry because its honest Wave-1 verdict is INCOMPLETE, not a
   stage gate.
7. `dependencies export-python-sbom` fails in this environment with
   "duplicate installed distribution: zarc-engineering" — a side effect of
   the editable-install hazard; SBOM export belongs to stage 19 readiness
   once the install hazard is cleaned and release trees exist.
8. Cross-repo checks (stage 4) must run against pinned, exact-clean OAIF and
   Studio checkouts only; E08 and the compatibility tracks own those pins.
9. Long-running/full campaigns (beyond the ~10-minute Wave-1 bound) remain
   E07/owner scope.

## 8. Gates

- Targeted: `PYTHONPATH=src python -m pytest tests/test_e06_lifecycle_campaign.py`
  — 14 passed, 10 subtests passed in 27.93s.
- Baseline guard: `PYTHONPATH=src python -m pytest tests/test_tooling_layout.py`
  — 2 failed, 2 passed, 12 subtests passed in 58.89s; the 2 failures are the
  pre-existing baseline failures (`test_inventory`,
  `test_no_legacy_imports_or_script_references`, caused by
  `tests/test_master_task_register_updates.py` importing retired `tools.*`
  modules), unchanged by this track.
- Full suite: verbatim totals recorded in `e06-track-report.md`
  (invocation `PYTHONPATH=src python -m pytest tests/`; bare `pytest` also
  collects pre-existing broken `simulation/**/test_run.py` scripts and exits
  with 7 collection errors — proven pre-existing at base `8101c5bd` via
  `git diff --name-only 8101c5bd HEAD`).
- Deterministic surface gates (4 relevant files combined):
  `PYTHONPATH=src python -m pytest tests/test_e06_lifecycle_campaign.py tests/test_tooling_layout.py tests/test_distribution_packaging.py tests/test_package_layering.py`
  — 4 failed, 69 passed, 1 warning in 45.55s: the 2 baseline
  tooling-layout failures plus the 2 owner-decision failures from the
  undeclared `integration` layer (§7 item 1). All E06 tests pass; both
  owner-decision failures were re-run standalone and reproduce
  deterministically on a clean tree.