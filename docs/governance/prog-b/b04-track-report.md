# Programme B Track B04 Report — Real-time execution and resource management

- Branch: `prog-b/b04-realtime-resources` (base `8101c5bd`, origin/main)
- Date: 2026-12-16
- Ownership declaration: `docs/governance/prog-b/b04-ownership.json`
- Track mandate: complete software scheduling models, timing observations,
  execution budget accounting, queue management, memory-pool accounting,
  stack observation, resource exhaustion handling and bounded workload
  analysis. Verification via virtual workload stress, reference-host
  benchmarks, resource-budget tests and simulated timing campaigns.
  Physical worst-case execution time remains separately deferred.

## Method

1. Audited the controlled requirement set (`docs/requirements/5.0.0/`,
   read-only) and existing coverage before writing code.
2. Implemented only genuinely missing applicable parts as a deterministic,
   pure-Python logical lockstep campaign under
   `simulation/providers/lockstep/` (timing/budget aspects of the lockstep
   provider area). No existing module was modified; the four owned platform
   files (`chain_budget.py`, `independent_timing_capture.py`,
   `capability_maturity.py`, `continuous_indicators.py`) were audited and
   found complete for their stated scope, so they are unchanged.
3. Added virtual workload stress tests, resource-budget tests and simulated
   timing campaigns, plus an honestly executed reference-host benchmark.

## Audit numbers

- Controlled real-time requirements: 29 `ZARC-RT-*` IDs in
  `requirements.csv`, all `DRAFT` / `NOT RUN` in the controlled documents
  (these documents are read-only for this track; no evidence rows were
  changed here).
- Existing coverage audited (unchanged): 79 test files under
  `tests/platform/`, 136 entries under `tests/`, including dedicated
  coverage for response-time analysis, runnable allocations, runtime
  contexts, isolation budgets, lock order, physical campaign assessment
  (RT-010/RT-012/RT-013 evaluation logic), runtime memory high-water
  (RT-012), record buffers, profiling and the four owned platform modules.

## Per-requirement state (29 ZARC-RT IDs)

State legend: IMPLEMENTED-VIRTUAL (new logical model + tests this PR),
PRE-EXISTING (coverage audited, unchanged), PARTIAL (related coverage
exists, remainder open), GAP (no applicable coverage identified),
DEFERRED (requires physical hardware; separately deferred by mandate).

| ID | State | Basis |
|----|-------|-------|
| RT-001 | PRE-EXISTING | Native Zephyr execution facilities live in `src/runtime/core` (B01/B05); physical execution NOT RUN. |
| RT-002 | PRE-EXISTING | `runnable_allocations.py`, `runtime_contexts.py` + dedicated tests. |
| RT-003 | PARTIAL | Allocation limits exist (`runnable_allocations.py` LIMITS); ISR work bounding on target is runtime-core territory; physical verification NOT RUN. |
| RT-004 | PRE-EXISTING | Local-execution independence covered by existing local-exchange boundaries; audited, no B04 gap found. |
| RT-005 | IMPLEMENTED-VIRTUAL | Finite memory-pool block bounds with counted exhaustion in the campaign; pre-existing: `isolation_budget.py`, `src/runtime/core/zephyr-tests/rt-005` (B01/B05). |
| RT-006 | PRE-EXISTING | `tests/platform/test_state_ownership.py`; design docs in A05-owned area (read-only here). |
| RT-007 | PRE-EXISTING | `lock_order.py` + `test_lock_order.py`. |
| RT-008 | IMPLEMENTED-VIRTUAL | Logical monotonic campaign clock with declared width, `clock_start_ns` and counted wraps (window constrained to half the clock range); physical clock verification NOT RUN. |
| RT-009 | DEFERRED | Timing interference from interrupts/DMA/caches/buses/flash requires physical instrumentation; recorded as integration item. |
| RT-010 | PRE-EXISTING + IMPLEMENTED-VIRTUAL | `physical_campaign.py` RT-010 assessment and `response_time_analysis.py` exist; this PR adds the virtual deadline model and a cross-check test. Physical execution NOT RUN. |
| RT-011 | GAP | No applicable UART request-admission deadline coverage identified in the audited virtual scope; open item (see integration items). |
| RT-012 | PRE-EXISTING | `simulation/runtime_memory.py` high-water summarisation (RT-012) and `physical_campaign.py` headroom logic; physical measurement NOT RUN. |
| RT-013 | IMPLEMENTED-VIRTUAL + PRE-EXISTING | Virtual queue occupancy with strictly-below-80-percent semantics (exactly 80% is HOLD, mirroring `physical_campaign.py`); physical assessment pre-existing. |
| RT-014 | PARTIAL | `isolation_budget.py` provides reserved-capacity admission; a virtual protected-capacity model was not added (follow-up candidate). |
| RT-015 | PRE-EXISTING | Health-reporting distinction lives in supervision/services code (out of B04 ownership); audited, unchanged. |
| RT-016 | PRE-EXISTING (runtime core) | Watchdog service rules in `src/runtime/core` headers (B01/B05); integration item. |
| RT-017 | IMPLEMENTED-VIRTUAL | Occurrence counts preserved under combined overload with hashed event evidence (stress test); pre-existing: record-buffer work. |
| RT-018 | GAP | Zbus observer execution-context analysis (SELECTED:ZBUS): analysis/documentation item; no applicable virtual coverage identified. |
| RT-019 | PRE-EXISTING + IMPLEMENTED-VIRTUAL | `runtime_contexts.py` reconciliation and `zephyr-tests/rt-019` (B01/B05); virtual stack reservation/high-water reconciliation added this PR. |
| RT-020 | PRE-EXISTING | Buffer-lifetime evidence modules audited (`memory_runtime_evidence.py`, record buffers); no B04 virtual gap identified. |
| RT-021 | DEFERRED (runtime core) | Power/frequency deadline preservation in runtime-core power budget (B01/B05); integration item. |
| RT-022 | DEFERRED (runtime core) | SMP/AMP core allocation in runtime-core SMP channel (B01/B05); `processor_domains.py` pre-existing; integration item. |
| RT-023 | DEFERRED (runtime core) | DMA coherency/barrier rules in runtime-core DMA boundary (B01/B05); integration item. |
| RT-024 | PRE-EXISTING | `independent_timing_capture.py` (owned, audited, unchanged) and `zephyr_trigger_capture.h`; hardware-triggered acquisition NOT RUN. |
| RT-025 | PARTIAL | Numeric conversion/arithmetic modules exist; full portable-algorithm precision specification remains a documentation item outside B04 code scope. |
| RT-026 | IMPLEMENTED-VIRTUAL + PRE-EXISTING | Campaign enforces CPU budget, queue items, static pool blocks and stack observation with defined exhaustion outcomes; `isolation_budget.py` admission model pre-existing and unchanged. |
| RT-029 | GAP | Accelerator admission/execution limits (SELECTED:ACCELERATOR): no applicable virtual coverage identified; open item. |
| RT-033 | PRE-EXISTING | Profiling modules and comparison tests exist; reference-configuration overhead measurement NOT RUN. |
| RT-034 | IMPLEMENTED-VIRTUAL | Deadline-miss detection with centrally counted, hashed misses under overload (logical supervision model); independent physical supervision remains a runtime integration item. |

Counts across the 29 IDs: 8 rows carry new virtual coverage this PR
(RT-005, RT-008, RT-010, RT-013, RT-017, RT-019, RT-026, RT-034),
11 are PRE-EXISTING (audited, unchanged), 3 are PARTIAL, 3 are GAP
(RT-011, RT-018, RT-029) and 4 are DEFERRED pending physical or
runtime-core work (RT-009, RT-021, RT-022, RT-023).

## Files changed

- `docs/governance/prog-b/b04-ownership.json` (new, committed first)
- `simulation/providers/lockstep/virtual_workload_campaign.py` (new)
- `simulation/providers/lockstep/reference_host_benchmark.py` (new)
- `tests/test_b04_virtual_workload_stress.py` (new)
- `tests/test_b04_resource_budget.py` (new)
- `tests/test_b04_timing_campaign.py` (new)
- `docs/governance/prog-b/b04-track-report.md` (this file)

No existing file was modified. Nothing under `src/runtime/core`,
`docs/requirements`, `interfaces`, `.github/workflows`,
`src/engineering/services`, non-lockstep simulation providers, or the
master task register was touched.

## Test evidence

All runs executed on the authoring host (Windows 11, CPython 3.14.10)
with `PYTHONPATH=<worktree>/src:<worktree>` matching CI configuration.

- B04 targeted tests: `tests/test_b04_virtual_workload_stress.py`,
  `tests/test_b04_resource_budget.py`, `tests/test_b04_timing_campaign.py`
  — 25 passed, 12 subtests passed.
- Combined regression gate (single run): `tests/test_apache_policy.py`,
  the four owned platform module tests
  (`tests/platform/test_chain_budget.py`,
  `test_independent_timing_capture.py`, `test_capability_maturity.py`,
  `test_continuous_indicators.py`) and the architecture/dependency gates
  (`test_architecture_relationships.py`, `test_architecture_startup.py`,
  `test_architecture_trace_report.py`, `test_architecture_verification.py`,
  `test_architecture_views.py`, `test_dependency_import_usage.py`) —
  60 passed, 38 subtests passed.
- Full suite: `python -m pytest tests -q` — 4 failed, 2627 passed,
  134 skipped, 2613 subtests passed in 510.78 s (8 m 30 s), executed on
  this branch. The 4 failures
  (`test_tooling_layout.py::test_inventory`,
  `test_tooling_layout.py::test_no_legacy_imports_or_script_references`,
  `test_vhl_infrastructure.py::test_revision_is_compared_not_just_pattern_matched`,
  `test_vhl_infrastructure.py::test_collected_manifest_records_the_revision`)
  are pre-existing: the same tests were re-executed on the base commit
  `8101c5bd` in a detached worktree and fail there identically. They
  reference the root `tools/` directory state and master-task-register
  test imports, outside B04 ownership; no B04 file is involved.
- NOT RUN: the native Renode/SIL Kit lockstep campaigns
  (`simulation/providers/lockstep`, `runtime-lockstep`) — their pinned
  external dependencies (Renode v1.17.1 client, SIL Kit 5.0.8, disposable
  network namespace) are absent on this host. No physical timing, WCET or
  acceptance claim is made anywhere in this track.

## Reference-host benchmark (honestly executed)

Command: `python simulation/providers/lockstep/reference_host_benchmark.py --repeats 3`

- Host: Windows-11-10.0.26300-SP0, AMD64, Intel64 Family 6 Model 186
  (12 logical CPUs), CPython 3.14.10.
- Workload: synthetic declared task set — 16 tasks, periods 1.0–2.5 ms,
  executions 10–40 µs, 50 µs quantum, 1 s logical window per campaign.
- Result (final clean run on an otherwise idle host, 2026-12-16):
  9,877 activations per campaign; median wall time 183,148,900 ns
  (repeats: 210,433,900 / 183,148,900 / 120,979,300 ns);
  ≈ 53,928 simulated activations per second of host wall clock;
  `result_sha256` identical across all three repeats (deterministic);
  plan SHA-256
  `670058f2699f77809bf888af4119d8913eb9010c24bc1bc72d21608f71188504`.
- Limitations (also emitted by the tool): synthetic workload, not a
  vehicle/customer workload; host wall clock measures Python harness
  throughput only; not a reference-target measurement, not WCET, not
  deadline evidence; the campaign is deterministic (identical
  `result_sha256` across repeats).

## Simulated timing campaigns

The three B04 test files constitute the simulated timing campaigns:
virtual workload stress (deterministic replay, bounded report size,
saturation/exhaustion fixtures), resource-budget tests (per-period budget
accounting and reset, strictly-below-80% queue occupancy, pool reservation
and exhaustion, stack over-run) and timing campaign tests (ordered timing
rows, digest recomputation from the streamed evidence, deadline-miss
fixtures, counted counter wraps, and a cross-check that simulated maximum
responses stay within the conservative fixed-priority response-time
analysis bound plus one quantum of documented lockstep granularity).

## Integration items (for the PR body and other tracks)

1. `src/runtime/core` scheduling/timing C modules (`cyclic_exchange.c`,
   `lin_schedule.c`, `execution_c.cpp`, `broker_quota.c`, watchdog/power/
   SMP/DMA headers) belong to B01/B05. If the runtime adopts the campaign's
   accounting semantics (per-period CPU budget, queue refusal, pool block
   exhaustion, counted counter wraps), the logical verdicts here can serve
   as a shared specification baseline; nothing in this PR enforces anything
   on a target.
2. RT-011 (UART admission deadline), RT-018 (zbus observer analysis) and
   RT-029 (accelerator limits) have no applicable virtual coverage in the
   audited scope; they need either a follow-up virtual increment or an
   analysis/documentation increment by the owning track.
3. The native lockstep campaigns remain NOT RUN without their pinned
   Renode/SIL Kit dependencies; a host with those dependencies must execute
   them before any physical-scope claim for RT-010/RT-012/RT-013.
4. Controlled `trace.csv` evidence rows for the RT requirements stay
   `NOT RUN`; evidence promotion is a governance action outside this track
   (requirements docs are read-only here).

## Honesty statement

No benchmark number in this report is fabricated; the recorded benchmark
was executed on the host stated above with its limitations. No
certification, qualification or acceptance claim is made. Physical
worst-case execution time remains separately deferred per the track
mandate.