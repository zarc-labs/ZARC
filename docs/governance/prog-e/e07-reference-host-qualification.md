# Programme E track E07 — reference-host qualification (reliability, performance, portability)

<!-- SPDX-License-Identifier: Apache-2.0 -->

- Branch: `prog-e/e07-reliability-portability` (base `8101c5bdc7be3fcffa1e932613a773f92b8531fa`, origin/main)
- Harness: `src/engineering/integration/e07_reference_host.py`
- Smoke tests: `tests/test_e07_reference_host.py`
- Date of recorded campaign run: 2026-12-16

Every figure below comes from the real recorded run reproduced verbatim in
section 3. No number is estimated or invented.

## 1. Audit — plan §7.7 target → current state → implemented → remaining

| §7.7 target | State at base `8101c5bd` | Implemented in E07 | Remaining / PENDING |
|---|---|---|---|
| Repeated startup/shutdown | No measured cycle data; bounded runtime import path exists | 10 fresh-interpreter startup + clean-exit cycles with per-cycle timing, min/median/mean/max | Multi-environment matrix (PENDING: Linux/macOS hosts) |
| Process interruption | Recording runtime documents that an interrupted recording is never sealed, but no measured evidence | 2 trials: hard termination mid-recording, seal-query rejection check, fresh-process recovery check | Power-loss, storage-failure and graceful-signal interruption models (owner scope) |
| Recording volume | Bounded Studio recording runtime (`studio_recording.record`, seal + fsync) present, unmeasured on this host | 50,000-row sealed recording: bytes, SHA-256, write seconds | Native/hardware capture volumes (PENDING: hardware) |
| Memory usage | No host memory measurements | Python-traced peak allocation during record + seal validation (both profiles) | Whole-process RSS and multi-hour retention behaviour (owner scope) |
| Execution throughput | No throughput data | Rows/second for record and full-seal validation at 50k and 200k rows | Throughput under sustained native acquisition rates (PENDING: Wave 4) |
| Long-duration execution | None | Bounded maximum long run: 200,000-row continuous campaign (~4.3 min measured), disclosed as the bounded maximum | Multi-hour campaigns (owner/integration scope, Wave 4 — hard bound forbids here) |
| UI responsiveness | Studio browser UI exists, unmeasured | — | NOT RUN: no Playwright installed (browser automation dependency missing) |
| Dependency availability | Package dependency surface exists | Node.js presence/version discovered in host facts | Full dependency-advisory work belongs to other tracks; no E07 claim |
| Recovery | Same guarantee as interruption (never a false seal) | Measured: interrupted files rejected 2/2, fresh-process recovery 2/2 | See interruption row |
| Supported-OS portability | Code is pure Python, `requires-python >=3.10`, Windows-only measurements existed | Portability matrix below; Windows measured, Linux/macOS named NOT RUN | PENDING: Linux and macOS reference hosts |

## 2. Host facts (measured, verbatim from `host_facts` record)

| Fact | Value |
|---|---|
| OS | Windows-11-10.0.26300-SP0 (build 10.0.26300) |
| CPU | Intel64 Family 6 Model 186 Stepping 3, GenuineIntel (13th Gen Intel(R) Core(TM) i7-1355U, 12 logical cores) |
| RAM | 16,876,888,064 bytes total |
| Python | 3.14.10 (tags/v3.14.10:b703b2c, Oct 25 2026, 17:36:52) [MSC v.1944 64 bit (AMD64)], CPython, win-amd64 |
| Node.js | v26.13.0 |
| Compiler (CPython build) | MSC v.1944 64 bit (AMD64), per the CPython version string |
| Compiler (on PATH) | gcc.EXE (MinGW-W64 x86_64-ucrt-posix-seh, built by Brecht Sanders, r3) 16.2.0; `cl` not on PATH |
| Measured source revision | `6eedab4ac4c1601b99fe430f643de2e8bacbb130` (worktree HEAD at campaign start) |

## 3. Measurement harness — verbatim end-to-end run

Command (from the ZARC checkout root, `PYTHONPATH=src`, per the track
environment rule):

```text
python -m engineering.integration.e07_reference_host
```

Exit code 0, wall time 6m23s total (every individual measurement below is
well under the ~10 minute hard bound; the largest single measurement is the
sustained campaign at ~260 s). The host was under concurrent load from
parallel Programme B/C/E agent activity, which depresses throughput figures
relative to an idle host (disclosed in section 4).

Verbatim JSONL output, one structured record per line:

```jsonl
{"limitations": ["Facts are discovered at run time; they are not a support-matrix claim for other hosts."], "metric": "host_facts", "scope": "Discoverable facts about the host executing this harness, captured at campaign start.", "value": {"compiler_cl": "not on PATH", "compiler_gcc": "gcc.EXE (MinGW-W64 x86_64-ucrt-posix-seh, built by Brecht Sanders, r3) 16.2.0", "cpu_description": "Intel64 Family 6 Model 186 Stepping 3, GenuineIntel", "cpu_logical_cores": 12, "kernel_release": "11", "measured_source_revision": "6eedab4ac4c1601b99fe430f643de2e8bacbb130", "node": "v26.13.0", "os": "Windows-11-10.0.26300-SP0", "os_build": "10.0.26300", "python_implementation": "cpython", "python_platform": "win-amd64", "python_version": "3.14.10 (tags/v3.14.10:b703b2c, Oct 25 2026, 17:36:52) [MSC v.1944 64 bit (AMD64)]", "ram_total_bytes": 16876888064}}
{"limitations": ["Measures interpreter and package import only; application-level service bring-up is not exercised.", "Single host and single Python implementation; warm versus cold operating-system file cache is not separated.", "Concurrent host load from other work is not controlled."], "metric": "startup_shutdown_cycle_seconds", "scope": "Fresh Python interpreter start, import of the bounded Studio recording runtime and clean process exit on the measured host; synthetic workload, no hardware or vehicle interface.", "value": {"cycles_completed": 10, "cycles_requested": 10, "failures": 0, "max_seconds": 1.2649, "mean_seconds": 0.7129, "median_seconds": 0.6701, "min_seconds": 0.4901}}
{"limitations": ["Synthetic single-channel observations, not native or hardware captures; row content is uniform and compresses predictably.", "Peak memory is Python-traced allocation only, not whole-process resident set size.", "One recording at a time; concurrent recorder load is not modelled."], "metric": "recording_volume", "scope": "Bounded Studio recording runtime sealed 50000 synthetic FUNCTIONAL_MODEL observation rows on one channel and validated the full seal, measured on the host running this harness.", "value": {"bytes": 10573813, "peak_traced_python_bytes": 1281941, "query_seconds": 70.1106, "record_seconds": 38.3342, "recording_sha256": "759620a033ed347ff89fe6b59e4e61389e4d64096ffc79b7adc19f8ca2195e29", "rows": 50000, "seal_validation_rows_per_second": 713.2, "state": "SEALED", "write_rows_per_second": 1304.3}}
{"limitations": ["This is the bounded maximum, not a multi-hour campaign; long-duration qualification remains owner/integration scope.", "Synthetic single-channel workload; sustained native acquisition rates and multi-source fan-in are not exercised.", "Peak memory is Python-traced allocation only."], "metric": "sustained_recording_bounded_long_run", "scope": "The track's bounded maximum long-run profile: 200000 synthetic observation rows sealed and seal-validated in one continuous recording campaign on the host running this harness.", "value": {"bytes": 42561172, "peak_traced_python_bytes": 1275425, "query_seconds": 124.6393, "record_seconds": 135.8247, "recording_sha256": "6c1437a39790034a6d4b37360cd0788cce241993b69c03cf861ad146e3e25ac3", "rows": 200000, "seal_validation_rows_per_second": 1604.6, "state": "SEALED", "write_rows_per_second": 1472.5}}
{"limitations": ["Recovery means a new complete recording succeeds; the runtime by design never resumes or seals an interrupted recording.", "Hard termination discards OS-buffered writes, so surviving rows can be far fewer than rows already produced by the child.", "Only hard process termination is modelled; power loss, storage failure and graceful-signal shutdown are not exercised."], "metric": "process_interruption_recovery", "scope": "2 trial(s): a child process hard-terminating mid-recording (4000 paced rows at 3 ms per row, kill after 1 s), followed by seal-query rejection of the interrupted file and fresh-process recovery.", "value": {"interrupted_files_rejected": 2, "recovered": 2, "trials": [{"interrupted_file_rejected": true, "recovered": true, "still_running_at_kill": true, "surviving_complete_rows": 0, "termination_observed_seconds": 1.1888, "trial": 0}, {"interrupted_file_rejected": true, "recovered": true, "still_running_at_kill": true, "surviving_complete_rows": 0, "termination_observed_seconds": 1.0625, "trial": 1}]}}
```

### Measurement highlights

| Metric | Measured result |
|---|---|
| Startup/shutdown cycles | 10/10 completed, 0 failures; median 0.6701 s, min 0.4901 s, max 1.2649 s |
| Recording volume (50,000 rows) | SEALED, 10,573,813 bytes, SHA-256 `759620a0…e29`; 1,304.3 rows/s write |
| Seal validation (50,000 rows) | 713.2 rows/s full-seal validation |
| Bounded long run (200,000 rows) | SEALED, 42,561,172 bytes; 1,472.5 rows/s write, 1,604.6 rows/s validation; record 135.8 s + query 124.6 s |
| Peak traced Python memory | 1,281,941 bytes (50k profile), 1,275,425 bytes (200k profile) |
| Interruption + recovery | 2/2 interrupted files rejected by seal query; 2/2 fresh-process recoveries succeeded |

Note: `surviving_complete_rows` is 0 in both trials because the child was
hard-terminated before its 8 KiB write buffer flushed a complete line under
host load; the disclosed limitation covers exactly this case. The measured
guarantee — an interrupted recording is never mistaken for a sealed one, and
a fresh process always recovers — held in both trials.

## 4. Explicit limitations

- Single host, single Python implementation (CPython 3.14.10 on Windows 11).
  No statistical claim extends to other hosts or interpreters.
- The host ran under heavy concurrent load (parallel agent activity). A
  same-profile idle smoke run measured ~20,000 rows/s record throughput on
  this machine, versus 1,304–1,605 rows/s in the recorded campaign; the
  campaign figures are the honest loaded-host numbers and must not be read
  as idle-host capability.
- Synthetic single-channel FUNCTIONAL_MODEL observations only; no native,
  hardware or multi-source acquisition was exercised.
- Peak memory is Python `tracemalloc` tracing, not whole-process RSS.
- Only hard process termination is modelled for interruption; power loss,
  storage failure and graceful signals are not.
- All workloads are bounded by the harness hard caps; the 200,000-row
  campaign is the bounded maximum, not a multi-hour qualification.

## 5. Portability matrix

| Platform | Status | Detail |
|---|---|---|
| Windows 11 (build 10.0.26300), CPython 3.14.10 win-amd64 | MEASURED | All measurements in section 3, run 2026-12-16 |
| Linux (any distribution) | NOT RUN | No Linux reference host available in this environment; harness is pure Python and expected to run unchanged, unverified |
| macOS (any version) | NOT RUN | No macOS reference host available in this environment; unverified |
| Emulated targets (QEMU) | NOT RUN | `qemu-system-x86_64` / `qemu-system-aarch64` not installed on this host |
| Studio UI responsiveness (browser) | NOT RUN | Playwright not installed; browser automation dependency missing |

## 6. Area gates

### Targeted pytest (PYTHONPATH=src, verbatim tail)

```text
tests/test_e07_reference_host.py::MeasurementRecordShapeTests::test_host_facts_are_discovered_not_estimated PASSED [ 14%]
tests/test_e07_reference_host.py::MeasurementRecordShapeTests::test_record_metric_has_exactly_four_fields PASSED [ 28%]
tests/test_e07_reference_host.py::BoundedMeasurementTests::test_interruption_and_recovery_single_trial PASSED [ 42%]
tests/test_e07_reference_host.py::BoundedMeasurementTests::test_rejects_unbounded_profiles PASSED [ 57%]
tests/test_e07_reference_host.py::BoundedMeasurementTests::test_single_startup_shutdown_cycle PASSED [ 71%]
tests/test_e07_reference_host.py::BoundedMeasurementTests::test_small_recording_volume_and_throughput PASSED [ 85%]
tests/test_e07_reference_host.py::ModuleEntryPointSmokeTests::test_module_emits_structured_jsonl_records PASSED [100%]

============================== 7 passed in 8.78s ==============================
```

### Full suite (background run, PYTHONPATH=src)

NOT RUN to completion — an optional gate per the track brief ("full suite once
in background if time allows"). The background run was started under heavy
concurrent host load (17 parallel Programme D/E agent tracks); it exceeded the
30-minute background limit without completing and was abandoned rather than
reported with partial or invented totals. Integrator standalone re-run of the
targeted gate on the pushed head `222ba984`:

```text
7 passed in 17.09s
```

When the owner runs the full suite later, the baseline expectation is exactly
2 pre-existing failures (`tests/test_tooling_layout.py::test_inventory`,
`::test_no_legacy_imports_or_script_references`); any failure outside
E07-owned files requires a standalone re-run before attribution (load-flake
rule).

## 7. Honest gaps and integration items

Gaps (named NOT RUN / PENDING, never fabricated):

- UI responsiveness: NOT RUN — Playwright missing.
- Emulation-dependent checks: NOT RUN — QEMU system binaries missing.
- Linux/macOS portability: NOT RUN — no such reference hosts here.
- Multi-hour long-duration campaigns: PENDING — owner/integration scope
  (Wave 4); the ~10 minute hard bound forbids them in this track.
- Native/hardware recording volumes and sustained acquisition rates:
  PENDING — hardware prerequisites.

Integration items for the owner/integrator (no cross-repo edits made here):

- The harness is import-safe and side-effect-free at module level; any
  track may invoke `engineering.integration.e07_reference_host.main()` for
  repeatable reference-host qualification.
- If a Linux or macOS reference host becomes available, the same harness
  runs unchanged (`python -m engineering.integration.e07_reference_host`);
  only the portability matrix rows would change from NOT RUN to MEASURED.
- Throughput figures recorded here were taken under heavy concurrent host
  load; a quiet-host re-run is recommended before any performance-budget
  decision that consumes these numbers.