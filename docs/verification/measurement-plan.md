# Development measurement plan


Commit pin: 6c2d3dd931f6160e37ef81b81891b6733bc3f0a7
Status: candidate; quality and verification owners must approve thresholds for selected scopes. Record exact commit, configuration, tool version, environment, measurement procedure, raw result and limitations. Never mix physical and simulated samples.

| Metric | Definition and source | Proposed owner | Cadence |
| --- | --- | --- | --- |
| Python structural coverage | Executed statements and branch opportunities / measured opportunities from pinned coverage.py JSON; missing lines/branches retained | Software verification | Every required verify run |
| Native host coverage | GCC gcov line and branch report of portable C core host fixture; separate from native target | Platform verification | Every native-core host run |
| Native compiler matrix | Which workflows configure each native CMake package, on which runner, with which compiler; branches no CI configure selects stay untested rather than absent | Platform verification | Every native workflow change |
| Requirement implementation links | Number of distinct requirement/clauses with candidate links / all 428; distinguish assessed and accepted | Quality | Every implementation-register run |
| Requirement-to-test trace | Exact test-case links, broader candidate references and unassessed rows from requirement-test-trace.json | Software verification | Every implementation-register run |
| Interface observations | Scoped per-ID results and raw artifact digests for the baseline and revised native SIL fixture | Integration verification | Each native vehicle workflow run |
| Need linkage | Number of needs with at least one linked requirement / all 54; not semantic coverage | Requirements owner | Each validation-plan generation |
| Test execution | Passed, failed, skipped, canceled and not-run cases per exact configuration, report counts separately | Verification | Every applicable CI run |
| Terminology and review | Tracked files scanned, prohibited/direct/context matches, extraction errors, accountable dispositions / tracked files | Documentation and Quality | Every audit |
| Open defects | Counts by severity and age; verified closure/reopen counts | Quality | Weekly and gate |
| Review effectiveness | Findings by review stage, repeated defects and verified closure; compare equivalent scope, no invented rates | Quality | Weekly and gate |
| Requirement volatility | Added, removed, modified controlled requirement/clauses between identified revisions; signed decision separately | Requirements | Each revision |
| Timing and resources | Per allocated NFR, latency/deadline sample count, max and uncertainty; flash/RAM/stack/queue occupancy using declared denominator | Platform verification | Each approved configuration |

## Native toolchain boundary, measured 2026-12-24

Three workflows configure `src/runtime/core/tests` — `native-review.yml` (its `host` job over the
gcc/clang matrix, plus the package-consumer step), `smoke-test.yml` and `verify-priority-batch.yml` —
and each runs on an ubuntu image. The repository's only Windows leg is `portable-sdk-release` in
`.github/workflows/verify-distribution-packaging.yml` (`os: [ubuntu-24.04, windows-2025]`), which builds
`src/runtime/core` and its SDK consumer through `src/runtime/core/sdk/verify_install.py` and never
configures the tests package. Measured against `27994bcd`, `src/runtime/core/tests/CMakeLists.txt` holds
the single `elseif(MSVC)` branch in the whole native tree, applying `/W4 /WX /UNDEBUG` to
`test_execution`, `benchmark_execution` and `test_link_session`. No CI job compiles it.

The boundary is therefore stated, not hidden: a native result produced from an MSVC configure is a local
observation until a workflow records it, so it cannot be quoted as CI-covered, and the compiler strictness
above is unenforced rather than passing. Closing it needs either a Windows native job in the matrix or a
recorded decision to leave the branch compile-only.

## Development baseline

At PR #387 head `143068845c5c2b653bd4516c45144c144cb2c688`, required verify job 145699148536 ran 90 Python tests successfully and reported combined statement/branch coverage 78% (2301 statements, 420 missed, 990 branch opportunities, 232 partial branches as reported by coverage.py). Implementation register job 145699148304 reported 45 candidate-linked records, 381 unassessed and 0 accepted. PDF normative comparison covered 380 requirements and 46 clauses. These are revision-bound development observations, not assurance thresholds or independent verdicts.

Use the actual subsequent coverage reports for trends; do not aggregate differing scopes without documenting comparability. A development coverage floor may be proposed using the baseline; assurance coverage criteria, justified exclusions and unreachable-code review require owner acceptance under ZARC-VER-012. Physical timing, resource headroom and correlation are not measured by host coverage and remain outstanding. Review trends against corrective decisions and retain failures.

The required verify job uses a provisional 75% combined statement/branch development regression floor, below the measured 78% baseline. This is a conservative developer regression guard chosen for the current host suite, not an approved safety assurance threshold. Raise it as reviewed tests improve; never lower it silently to pass a failure.

The required host coverage job pins the CPython patch version, uses hash-verified coverage installation and retains tool-versions.txt with the coverage JSON. Hosted runner image identity and installed Poppler package versions are recorded, not claimed immutable. The aggregate development result is a separate revision-bound workflow record.


## Trace and observation review

The implementation-register workflow emits a trace row for each of the 382 requirements and 46 clauses. `CASE_LINKED` identifies an explicit Python unit test selector. `CANDIDATE_REFERENCE` identifies a broader test or design reference. `NOT ASSESSED` awaits a reviewed link. The generator rejects a missing selector or one outside its declared test files. Clause links are assessed separately. The test outcomes and measured code coverage remain in their exact-revision CI records.

The native vehicle workflow retains `interface-observations.json` in each variant's test report bundle. The report binds the commit and variant to source provenance, raw UART and stream digests, and scoped SIL observations for `INT-016`, `INT-017`, and `INT-025`. Review the stated fixture limits before relying on a result. Independent peer verification, approved interface conformance, physical correlation, and assessment of the other interfaces remain open.

Record uncovered code with the exact source and coverage revision. The independent verification owner must distinguish test gaps, justified exclusions and unreachable code, and approve any assurance threshold before use at a product gate.

## Current-process host runtime measurements

ZARC-SVC-029: `engineering.simulation.host_resources.measure_host_workload`
measures a trusted synchronous local workload using actual monotonic and CPU
clocks, Python allocation tracing, and where available Linux process storage
counters and lifetime peak RSS. The record retains every sample, failures,
unexecuted samples, configured candidate deadline and missing metric reasons.
Use a dedicated process and identify the workload and exact configuration.
Caller identities are declarations, not independently established provenance.
No physical ECU budget, network or power instrumentation, approved deadline,
clock uncertainty, or qualification is inferred. ZARC-RT-010/012/013 physical
campaigns and independent measurements remain open.
