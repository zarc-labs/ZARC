# Programme B — B03 track report: service lifecycle and composition

- Branch: `prog-b/b03-service-lifecycle` (base `8101c5bd`, origin/main)
- Date: 2026-12-19
- Scope mandate: service registration, discovery, dependency resolution,
  initialization, lifecycle transitions, availability, shutdown, restart,
  recovery, resource ownership, service allocation and distributed
  composition, verified with multi-service and multi-ECU virtual
  configurations, deterministic state-machine tests and
  dependency-loss/recovery scenarios.

## Requirement audit (controlled docs/requirements/5.0.0, READ-ONLY)

All audited requirements remain `DRAFT` / `NOT RUN` in the controlled
registers. Nothing here is an acceptance or certification claim; no
hardware or emulator verification was performed (NOT RUN by absence of
any such environment in this track).

| ID | Area | State before B03 | B03 action | State after B03 |
|----|------|------------------|------------|-----------------|
| ZARC-SVC-001 | Service descriptor publication/registry | Implemented (`service_registry.py`, tests) | Audit only; registry re-verified over the multi-service aggregate configuration | IMPLEMENTED (candidate), tests extended |
| ZARC-SVC-002 | Cyclic/unresolved/missing-dependency rejection | Implemented (`composition.py`) | Audit only; cyclic cross-ECU edge fixture added | IMPLEMENTED (candidate), tests extended |
| ZARC-SVC-003 | Startup readiness gating | Partially implemented (supervisor readiness) | Explicit withhold-until-success fixtures across ECU boundaries added | IMPLEMENTED (candidate), tests extended |
| ZARC-SVC-004 | Ordered resource release after failure | Mechanism existed (dependent-first cleanup) | Deterministic ordering-refusal and recovery-sequence tests added | IMPLEMENTED (candidate), tests extended |
| ZARC-SVC-005 | Quiescence rejects out-of-scope work | MISSING | Implemented: suspend/quiescent state, per-service `permitted_work` scope, `submit_work` gating, fail-closed default | IMPLEMENTED (candidate), new tests |
| ZARC-SVC-006 | Resume revalidation; stop/start distinct paths | MISSING | Implemented: `begin_resume` with dependency/feedback revalidation at admission and completion; STOPPED requires fresh STARTING reinitialization; resume does not consume the start counter | IMPLEMENTED (candidate), new tests |
| ZARC-SVC-007 | Reset invalidates session assumptions | MISSING | Implemented: `reset_session` with trusted cause, session epoch, ticket/clock/work-counter invalidation, epoch-assessed retained state (stale epochs refused) | IMPLEMENTED (candidate), new tests |
| ZARC-SVC-011 | Transition preconditions/deadlines/failure disposition | Catalog metadata validated; no enforced table | Implemented: module-level `TRANSITION_TABLE` enforced by every `begin_*`; bounded deadline window for all in-flight transitions; defined TIMEOUT/FAILED/RESOURCE_EXHAUSTED fault disposition | IMPLEMENTED (candidate), new tests |
| ZARC-SVC-013 | Failure containment | Partially implemented (dependent blocking) | Blocking extended to in-flight and quiescent dependents; containment exercised for timeout, resource exhaustion and restart in a multi-ECU configuration | IMPLEMENTED (candidate, logical model only), tests extended |
| ZARC-PL-003 | Build-time composition refusal | Implemented (`composition.py`) | Audit only | IMPLEMENTED (candidate), pre-existing tests |
| ZARC-SYS-011 | Component descriptor schema | Implemented outside B03 ownership (`component_contract.py`) | Audit only; composition-level acceptance fixtures pre-existing | IMPLEMENTED (candidate), no B03 change |
| ZARC-SVC-018 | Vehicle-mode coordination | Implemented outside B03 ownership (`vehicle_mode.py`) | Audit only | Not touched by B03 (other track owns the file) |
| ZARC-SVC-012, -014..-016, -019, -021, -023, -025..-029 | Cancellation, diagnostics, calibration, network management, power, discovery bindings | Out of B03 scope | No change | Unaudited for B03 |

## Files changed

- `docs/governance/prog-b/b03-ownership.json` (new; ownership declaration)
- `src/engineering/services/lifecycle_supervision.py` (extended: enforced
  transition table, stop/suspend/resume/reset, quiescent work scoping,
  session epochs; all existing public behaviour preserved)
- `tests/test_b03_lifecycle_transitions.py` (new; deterministic
  state-machine tests for SVC-004/005/006/007/011/013 disposition)
- `tests/test_b03_distributed_composition.py` (new; multi-service and
  multi-ECU virtual configurations, cross-ECU dependency loss and
  recovery, registry publication over the aggregate)
- `docs/governance/prog-b/b03-track-report.md` (this file)

No file outside the declared ownership list was modified. Controlled
requirements, interfaces, simulation fixtures, runtime core and other
tracks' service modules were read-only inputs.

## Test evidence (synthetic host only)

- New B03 tests: `tests/test_b03_lifecycle_transitions.py` +
  `tests/test_b03_distributed_composition.py`: 20 passed, 50 subtests.
- Pre-existing owned-module suites (lifecycle supervision, registry,
  composition/services, controller placement, deployment journal,
  component outcomes, configuration applicability): 47 passed, 50
  subtests — no regressions.
- `tests/test_apache_policy.py` + architecture tests
  (relationships, startup, trace report, verification, views): 30 passed,
  29 subtests.
- Full suite (`python -m pytest tests -q`): 2 failed, 2624 passed, 134
  skipped, 2651 subtests passed in 9m27s. Both failures
  (`tests/test_tooling_layout.py::test_inventory`,
  `test_no_legacy_imports_or_script_references`) reproduce unchanged at
  base commit `8101c5bd` and are pre-existing on main, not B03
  regressions. First full-suite attempt exceeded the 10-minute gate
  under heavy parallel-track machine contention; the rerun completed
  within it.
- Environment note: a user-level editable install of `zarc-engineering`
  points at another worktree (`prog-b-wt/b06/src`); all B03 test runs
  above were executed with `PYTHONPATH` pinned to this worktree's `src`
  and verified by import path. This is an environment hazard for every
  parallel track, not a repository change.
- NOT RUN: hardware, emulator, Renode/QEMU execution, independent-peer
  verification, performance/endurance measurement.

## Integration items (for the PR body / other tracks)

1. Runtime-side lifecycle ownership (`src/runtime/core`
   `lifecycle_ownership.c`, `guest_lifecycle.c`, owned by B01/B05): if
   runtime lifecycle is ever bound to this supervisor vocabulary, the
   module-level `TRANSITION_TABLE` in
   `src/engineering/services/lifecycle_supervision.py` is the single
   approved transition contract to mirror. The supervisor is explicitly
   logical-only; it takes no engine authority.
2. SOME/IP discovery reporting of restart behaviour (ZARC-CON-021,
   interfaces track): registry observation states now include
   `QUIESCENT`/`STOPPED` consistently with `service_registry.STATES`;
   any host binding should reuse that vocabulary.
3. Vehicle-mode coordination (ZARC-SVC-018, `vehicle_mode.py` owner):
   supervisor suspend/resume/reset is per-service logical state only and
   deliberately does not conflate host and controller lifecycle.

## Honesty statement

No requirement was marked ACCEPTED or DONE. All evidence above is
logical-model test evidence on a synthetic host. Deployment, physical
arbitration, catalog authenticity and native readiness remain
`NOT RUN`/`NOT ASSESSED` in every produced artifact.