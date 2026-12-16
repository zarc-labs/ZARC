# Programme B — Track B08 report: diagnostics, persistence and updates

- Branch: `prog-b/b08-diagnostics-persistence` (base `8101c5bd`, origin/main)
- Ownership declaration: `docs/governance/prog-b/b08-ownership.json` (committed first)
- Date: 2026-12-16
- Status: development-level verification only. No certification claims, no
  hardware execution, no production update or rollback runs. All controlled
  requirement rows remain `DRAFT` / `NOT RUN` in the read-only register; this
  report does not change them.

## 1. Requirement audit (before implementation)

B08-relevant controlled requirements were identified from
`docs/requirements/5.0.0/requirements.csv`, `trace.csv` and the master task
register bindings (read-only inspection):

| ID | Theme | Pre-existing state at base |
| --- | --- | --- |
| ZARC-ADOPT-017 | Versioned diagnostic service catalog | `src/runtime/core/src/diagnostic_catalog.c` + header implemented; C campaign `src/runtime/core/tests/test_diagnostic_catalog.c` (CMake) exists; no Python-runnable contract check |
| ZARC-SVC-010 | Persistent block consistency/atomicity | `src/engineering/services/persistent_block.py` implemented with two-slot POSIX contract; `tests/engineering_services/test_persistent_block.py` (10 tests, POSIX-gated); no systematic corruption matrix or multi-round regression campaign |
| ZARC-ADOPT-005 | Calibration record atomic activation (register-bound to persistent_block) | Block-level interrupted-activation and stale-revision refusals covered; no restart/reconcile campaign |
| ZARC-ADOPT-028 | Coordinated multi-controller updates | `src/engineering/platform/coordinated_update.py` implemented; `tests/platform/test_coordinated_update.py` (2-node fixture only); no interruption-at-every-position matrix, no restart replanning, no event-budget regression |
| ZARC-TEC-004 | Approved-path update recovery | `rollback_last` authorization and `signed_campaign` recovery steps exist; no checkpoint-persisted recovery campaign |
| ZARC-ASR-007 | Recovery validation at durable boundaries | `campaign_journal.py` checkpoint/resume exists with basic refusals; missing/symlinked/non-regular checkpoint artifacts surfaced as untyped `OSError`; no interruption+restart campaign |
| ZARC-ASR-030 | State-schema compatibility across replacement | `persistent_block.migrate` transitions covered by existing tests; no schema-transition refusal campaign at block level beyond existing suite |
| ZARC-ENG-033 | Installation vs post-activation acceptance | `post_activation_health.py` + tests implemented and passing (needs local openssl); unchanged |
| ZARC-ENG-035 / ZARC-ADOPT-077 | Maintenance turnaround / lifecycle tooling history | `maintenance_turnaround.py` + tests implemented and passing; diagnostic history tooling lives in simulation/studio modules outside B08 ownership |
| ZARC-HOST-015 | Fleet pause/recovery decisions | Single-campaign held/resume semantics exist in `coordinated_update.py`; fleet-cohort rollout simulation is outside B08 files |
| ZARC-PL-025 | Deployment-unit artifact replacement policy | Not covered by B08-owned files; audit-only finding |
| ZARC-SVC-015 / SVC-016 / SVC-025 | Diagnostic event manager, sessions, freeze frames | Implemented in `src/engineering/simulation/diagnostic_events.py` / `diagnostic_session.py` with tests under `tests/simulation/`; outside B08 ownership — audit-only, see integration items |

All rows above were `NOT RUN` in `trace.csv` at base; nothing in this track
changes that (requirements documents are read-only).

## 2. What was implemented (genuinely missing parts)

1. `src/engineering/platform/campaign_journal.py` — `resume_campaign` now
   refuses a missing, symlinked or non-regular checkpoint artifact with an
   explicit `ValueError` ("checkpoint artifact unavailable or not a regular
   file") instead of an untyped `OSError`. Corrupted-artifact refusal is now
   type-consistent with every other refusal path. No other behaviour changed.
2. `tests/test_b08_diagnostic_catalog_contract.py` (new) — compiles the owned
   `diagnostic_catalog.c` from repository source with the host C compiler
   (`-Wall -Wextra -Werror`) and drives the public ABI through `ctypes`:
   publication rules, distinct configured response codes, entry allocation
   bounds and duplicates, admission outcome codes (positive/unsupported/
   unavailable/denied), DTC mapping bounds, availability transitions and a
   restart scenario that reinstalls identical admitted data. Skips cleanly on
   hosts without a C compiler; the authoritative CMake C campaign is untouched.
3. `tests/test_b08_persistence_regression_campaign.py` (new) — persistence
   regression campaign on a real two-slot POSIX block directory:
   13-case corrupted-artifact matrix (payload/integrity/policy/generation/
   schema tampering, truncation, garbage, duplicate keys, oversize, empty,
   symlink and directory slots), both-slots-corrupt unavailability, generation
   floor refusal, interrupted-write `COMPLETION_UNKNOWN` reconciliation across
   restarts, and a multi-round write/restart/degrade/authorized-recover loop
   ending in budget-exhaustion refusal. A corrupted artifact is never silently
   accepted in any scenario. POSIX-gated like the existing suite.
4. `tests/test_b08_update_lifecycle_campaign.py` (new) — simulated update
   lifecycle campaign:
   - virtual coordinated update over a 3-node dependency chain: full install,
     interruption at every position (offline / interrupted / unhealthy),
     authorized reverse-order recovery, refusal of unauthorized and
     wrong-order rollback, unapproved-window campaigns refused in both
     directions, restart that re-plans only the remaining nodes from admitted
     revisions (ASR-007 style, in-memory), and the 256-event budget bound;
   - digest-pinned campaign checkpoints (cryptography 50.0.0-gated, matching
     the existing suite): restart replay from the pinned artifact,
     corrupted-checkpoint matrix (truncation, byte flip, schema/plan/digest
     tampering, empty), missing/replaced/non-regular artifact refusal,
     wrong-fingerprint and oversize refusal, changed plan/key/image refusal,
     and authorized virtual recovery across a checkpoint boundary.

No changes were made to `diagnostic_catalog.c`/header, `persistent_block.py`,
`coordinated_update.py`, `post_activation_health.py` or
`maintenance_turnaround.py`: the audit found their behaviour complete for the
applicable B08 scope; the gaps were in verification campaigns and the one
refusal-typing hardening above.

## 3. Files changed

- `docs/governance/prog-b/b08-ownership.json` (new, committed first)
- `docs/governance/prog-b/b08-track-report.md` (new, this file)
- `src/engineering/platform/campaign_journal.py` (refusal hardening, +6/-1)
- `tests/test_b08_diagnostic_catalog_contract.py` (new)
- `tests/test_b08_persistence_regression_campaign.py` (new)
- `tests/test_b08_update_lifecycle_campaign.py` (new)

## 4. Test evidence (honest totals)

Host: Windows (win32), Python 3.14.10, gcc (mingw64), OpenSSL 3.5.9,
cryptography 50.0.0 (installed into the user site during this track to run
the journal campaign; environment-only change, no repository change).

- Targeted B08 + neighbor suites
  (`test_b08_*`, `test_persistent_block`, `test_post_activation_health`,
  `test_maintenance_turnaround`, `test_coordinated_update`,
  `test_campaign_journal`, `test_signed_campaign`, `test_update_review`):
  44 passed, 17 skipped (all skips are the POSIX-gated persistence suites on
  this Windows host), 36 subtests passed.
- POSIX evidence via WSL Ubuntu (Python 3.14.4):
  `tests.test_b08_persistence_regression_campaign` +
  `tests.engineering_services.test_persistent_block`: 17 passed, OK.
- Gates: `tests/test_apache_policy.py`, `tests/test_reuse_coverage.py` and the
  five `test_architecture_*` suites: 32 passed, 70 subtests passed.
- `diagnostic_catalog.c` compiles clean with `-Wall -Wextra -Werror`.
- Full suite: the whole `tests/` tree was executed, split into two runs
  because a single combined run exceeds the 10-minute gate budget:
  - Run 1 (`--ignore=tests/simulation --ignore=tests/local_exchange
    --ignore=tests/studio_integration_gate.py`): 1632 passed, 32 skipped,
    1747 subtests passed, 6m32s.
  - Run 2 (`tests/simulation tests/local_exchange
    tests/studio_integration_gate.py`): 989 passed, 109 skipped, 877 subtests
    passed, 3m08s.
  - Combined: 2621 passed, 141 skipped, 2624 subtests passed. The only 2
    failures are `tests/test_tooling_layout.py::test_inventory` and
    `::test_no_legacy_imports_or_script_references`, verified to fail
    identically on pristine `origin/main` (8101c5bd) in the main checkout;
    they are pre-existing and unrelated to this track (a root `tools/`
    directory exists at base). All runs used `PYTHONPATH=src` because the
    shared host's editable `zarc-engineering` install points at another
    worktree (integration item 1).

Not run (stated honestly): any hardware-dependent behaviour, real flash/boot
activation, fleet-cohort rollout, power-loss or storage-endurance
qualification, and all `NOT RUN` acceptance verdicts in the controlled
register. The update lifecycle campaign is a simulation; `observe()` and the
checkpoint reports keep `production_authority: false`,
`durable_recovery: NOT RUN` and `acceptance: NOT RUN`.

## 5. Integration items

1. Environment: the host-wide editable install of `zarc-engineering`
   (`~\AppData\Roaming\Python\Python314\site-packages\__editable__.zarc_engineering-0.1.0.pth`)
   points at `C:\workspace\prog-b-wt\b06\src`. Until the integrator resolves
   it, every track must run pytest from its own worktree with
   `PYTHONPATH=src` or it will silently test the wrong tree.
2. ZARC-SVC-015/016/025 (diagnostic event manager, sessions, freeze frames):
   implemented in `src/engineering/simulation/` and covered by
   `tests/simulation/test_diagnostic_*.py`; those paths are outside B08
   ownership, so B08 adds no edits. If a track owning those modules wants
   freeze-frame/reset-retention campaign assertions mirrored here, coordinate
   through the integrator.
3. ZARC-PL-025 (deployment-unit artifact inventory/replacement policy) and
   ZARC-HOST-015 (fleet-cohort pause/recovery reporting): audited, not
   covered by B08-owned files; they belong to the artifact/deployment and
   fleet tracks.
4. ZARC-ADOPT-005 calibration-record scope: B08 verified the persistent-block
   level (interrupted activation, stale revision, schema transition refusal);
   calibration record range validation remains with the calibration owner.