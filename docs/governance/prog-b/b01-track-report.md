# Programme B track B01 — portable runtime core completion

<!-- SPDX-License-Identifier: Apache-2.0 -->

- Branch: `prog-b/b01-runtime-core` (base `8101c5bdc7be3fcffa1e932613a773f92b8531fa`, origin/main)
- Date: 2026-12-17
- Ownership declaration: [b01-ownership.json](b01-ownership.json)
- Status of this report: audit and verification evidence only. No requirement is
  marked ACCEPTED or DONE. No certification, acceptance or physical-timing claim
  is made. Physical WCET remains deferred per the track mandate.

## 1. Audit method

Controlled requirements were read (never edited) from
`docs/requirements/5.0.0/requirements.csv` and filtered for B01 topics:
portable C/C++ interfaces, initialization and shutdown, runtime state
management, error handling, bounded execution, memory management, concurrency
behavior, lifecycle recovery, native SDK packaging and compiler portability.
Each candidate was then audited against the existing implementation in
`src/runtime/core` (sources, installed headers, CMake package, host CTest
suite, SDK verification scripts) and against the repository gates.

## 2. Requirement audit

State legend: **pre-existing** = already implemented and wired with tests;
**implemented now** = completed by this track; **missing-deferred** = not
implementable/verifiable here, with reason.

| ID | Subject | State | Evidence |
| --- | --- | --- | --- |
| ZARC-TEC-001 | Portable domain logic independent of RTOS/vendor APIs | pre-existing | Portable C11 core with no Zephyr/OS headers; `zephyr/verify_execution_dependencies.py` audits build sources against RTOS names (8 unittests OK locally); CI strict GCC/Clang compile of `core.c` |
| ZARC-SVC-003 | Startup readiness only after initialization succeeds | pre-existing | `core.c` `zarc_start`/`zarc_ready` gate readiness on `hardware_ready` and dependency readiness; `tests/test_core.c` success and failed-initialization fixtures. A dedicated *delayed*-initialization fixture is not present; ordering is covered by the dependency-pass loop (gap noted, not claimed) |
| ZARC-SVC-004 | Ordered release after initialization failure | pre-existing | `zarc_start` rolls back via `zarc_stop` on failure; `test_core.c` asserts not-ready and released resource ownership after failed start |
| ZARC-SVC-006 | Revalidation on resume; reinitialize after stop | pre-existing | `zarc_quiesce`/`zarc_resume` recheck `hardware_ready` and dependencies; `zarc_fault` clears cached readiness so restart re-obtains it; `test_core.c` covers quiesce/resume/fault paths |
| ZARC-HOST-002 | Host-side validity invalidated after restart | pre-existing | `guest_lifecycle.c` `zarc_guest_restart` clears session/snapshot and epochs; `host_adapter.h` records the requirement; `test_guest_lifecycle.c` (122 checks) |
| ZARC-HOST-007 | Guest lifecycle independent of physical state | pre-existing | Logical guest state only in `guest_lifecycle.c`; no physical transition authority |
| ZARC-HOST-008 | Bounded guest shutdown readiness aggregation | pre-existing | `zarc_guest_window`/`zarc_guest_aggregate` with fixed cooperation window and counted approved fallback status |
| ZARC-HOST-013 | Independent host/guest startup, reset, maintenance availability | pre-existing | `host_adapter.h` contract; `test_host_adapter.c` (85 checks) |
| ZARC-HOST-012 | Independently replaceable host integration boundary | pre-existing | `host_adapter.c`/`host_binding.c` adaptation separated from the generic core; two-reference-configuration integration remains an analysis/integration obligation, not a software gap |
| ZARC-SYS-005 | Distinct lifecycle ownership (vehicle/resources/VM/services) | pre-existing | `lifecycle_ownership.c` + `test_lifecycle_ownership.c`; authority-matrix approval is owner-gated |
| ZARC-SYS-007 | Physical resource authority across reset/boot/maintenance/shutdown | pre-existing | `device_binding.c`, `hal_mapping.c`, `lifecycle_ownership.c` with registered tests |
| ZARC-ENG-037 | Approved allocation before runtime relocation activation | pre-existing | `relocation.c` + `test_relocation.c` (52 checks), state-valid/incompatible and recovery fixtures |
| ZARC-PL-013 | Memory placement constraints (TCM/cache/MPU) | pre-existing (software), physical deferred | Portable `rt_memory_map.h`, `placement.c` + tests; linker-map and physical startup evidence requires target hardware — NOT RUN |
| ZARC-CON-010 | Bounded transmission/reception through transport providers | pre-existing (software), physical deferred | `transport_profile.c`, `zephyr_bounded_ingress.h`/`zephyr_bounded_isr.h`; provider conformance on real targets NOT RUN |
| ZARC-RT-026 | CPU/stack/heap/queue budgets at isolation boundary | pre-existing (fixture level) | `rt_allocation.h` quota/reserve/release with over-limit refusals (`test_rt_native_gaps.h` via `test_core`); enforcement on a real isolation boundary is target work |
| ZARC-RT-004 | Local execution independent of host transport waits | pre-existing (software), timing deferred | Local invocation path in `core.c` does not wait on host transport; "timing remains within allocated bound during host outage" is a physical measurement — NOT RUN, WCET deferred |
| ZARC-TEC-011 | Pinned Zephyr west/CMake reference SDK workflow | missing-deferred | No west manifest or pinned Zephyr SDK exists in the repository and none can be validated here (no Zephyr SDK/emulator installed, installs prohibited). Recorded as an integration item; `zephyr/` audit gate and `verify_execution_dependencies` are the existing software surface |
| ZARC-ADOPT-035 / ZARC-DX-001 / ZARC-ADOPT-044 | Reproducible SDK, developer onboarding, migration reference | pre-existing (packaging surface) | `sdk/verify_install.py` (build/install/relocate/consume), `sdk/consumer`, `sdk/verify_install_surface.py`, `package-scope.md`, CMake package exports `Zarc::native`/`Zarc::execution`/`Zarc::trust`. Timed clean-machine onboarding and independent-integrator migration exercises are process evidence — NOT RUN here |
| ZARC-VER-002 / ZARC-VER-010 | Toolchain pinning, static analysis, compiler warnings | pre-existing (CI) | `.github/workflows/verify-native-core.yml` and `native-review.yml` (read-only for this track) run GCC/Clang strict compiles, `-fanalyzer`, `clang --analyze`, UBSan/ASan and coverage. Local equivalents re-run below where the toolchain permits |

Audit totals: 22 requirement IDs audited; 21 pre-existing (software surface
complete or fixture-level complete); 1 missing-deferred (ZARC-TEC-011
west/SDK workflow). The new drift gate in section 3 is supporting
verification software, not a requirement implementation. Physical/hardware
aspects of PL-013, CON-010, RT-026, RT-004 are deferred by mandate (never
claimed).

## 3. Implemented now

The audit found the portable core already implemented, installed, tested and
wired into CI. The one genuinely missing protection was a drift gate: nothing
in the repository failed if a portable source, module test or installed header
left its CMake wiring. This track adds:

- `tests/test_b01_runtime_core_inventory.py` (4 tests): every portable
  C/C++ source under `src/runtime/core/src` is referenced by a CMake library
  target; every module regression test is registered in the host or package
  CMake projects (recorded standalone-harness exception for `test_check.c`);
  every module with a registered test contributes its source to the delivered
  `zarc_native` library; installed header inventory lists match the include
  tree. Mutation-verified: an unregistered probe source makes the gate fail;
  after removal it passes again.

No file under `src/runtime/core` required modification. Protocol modules
(doip, isotp, lin_schedule, cyclic_exchange, cbor_schema, contract_semantics,
domain_compat, interop_profile, advisory_inference, ai_gate,
diagnostic_catalog) belong to tracks B02/B05/B08/B10 and were not touched.

## 4. Verification run locally (2026-12-17, Windows x64)

Host toolchains available: GCC 16.2.0 (MinGW-w64 UCRT) and Microsoft Visual
Studio 18 BuildTools (MSVC v180). Clang is not installed.

| Gate | Result |
| --- | --- |
| Host CTest suite, GCC (MinGW Makefiles, Debug): `cmake -S src/runtime/core/tests` + `ctest` | 75/75 passed (184 s) |
| Package build + CTest, MSVC (Visual Studio generator, Release): `cmake -S src/runtime/core` + `ctest -C Release` | 3/3 passed (native_install_surface, diagnostic_readonly_session, redundant_replica_observation) |
| SDK exercise `python src/runtime/core/sdk/verify_install.py --core src/runtime/core` | PASS: install-surface gate, build, install, relocate, consumer build and consumer CTest 3/3 |
| Install-surface gate `sdk/verify_install_surface.py` | PASS: 238 translation units scanned, 96 headers reached = 96 installed, 2 documented exclusions |
| Targeted pytest (apache policy, 5 architecture tests, native source anchors, native evidence, header status surface, component delegation, source discovery, B01 inventory) | 93 passed, 67 subtests passed |
| `python -m pytest tests/test_apache_policy.py -q` | 2 passed |
| Zephyr RT-001 dependency gate: `python -m unittest discover -s src/runtime/core/zephyr` | 8 tests OK |
| Strict GCC compile of `core.c` (`-Wall -Wextra -Werror -pedantic -Wconversion -Wsign-conversion -fsyntax-only`) | PASS |
| GCC static analysis (`-fanalyzer`) on `core.c` | PASS |
| Release-mode `test_check.c` harness (`-DNDEBUG`, C and executed) | PASS |
| Coverage instrumentation of `core.c` under `test_core` (host instrumentation only, not target coverage) | 99.48% of 192 lines executed; 100% of 316 branches executed |
| Full pytest suite (`python -m pytest tests -q`) | 2590 passed, 3 failed, 147 skipped, 2601 subtests passed in 664.6 s. The 3 failures are all in `tests/test_tooling_layout.py` and are pre-existing on the clean base tree (re-verified with this track's files stashed); they are Windows path-format assertions unrelated to B01 and were not modified |

## 5. NOT RUN

- Clang compile and `clang --analyze`: clang not installed on this host.
- ASan/UBSan locally: the installed MinGW GCC ships no sanitizer runtime
  (`-fsanitize=undefined` fails to link). CI workflows
  `verify-native-core.yml` / `native-review.yml` run UBSan (GCC) and
  ASan+UBSan (Clang); those runs were not executed here.
- Zephyr reference build, Renode/QEMU/emulated targets: no Zephyr SDK or
  emulator installed; installs prohibited for this track.
- Redundant loopback fixture: registered Linux-only in CMake; not run on this
  Windows host.
- Physical hardware, physical memory placement, physical transport
  conformance, timed clean-machine onboarding, independent-integrator
  migration, and all physical WCET: NOT RUN / deferred by mandate.
- MSVC build of the host test project (`src/runtime/core/tests`): the package
  and consumer were built with MSVC; the host test project was built and run
  with GCC only.

## 6. Integration items (for other tracks / owner)

1. ZARC-TEC-011: no pinned west manifest or Zephyr SDK workflow exists in the
   repository. Creating one requires the Zephyr SDK, license review of offline
   caches and owner decisions on pinning; it is out of scope for B01 software
   and cannot be validated without installed tooling.
2. Protocol-module needs encountered during the audit (e.g. contract parity
   files) remain with B02/B05/B08/B10; B01 modified none of them.
3. `test_redundant_loopback` is Linux-only in CMake; a Windows port, if
   desired, is a follow-up for the native core owner.
4. The delayed-initialization fixture for ZARC-SVC-003 acceptance is not
   present; ordering is covered, a dedicated delayed case would strengthen the
   evidence and is left to the core owner.

## 7. Files changed by this track

- `docs/governance/prog-b/b01-ownership.json` (new)
- `docs/governance/prog-b/b01-track-report.md` (new, this file)
- `tests/test_b01_runtime_core_inventory.py` (new)

No controlled requirement records, no prohibited paths, and no
`src/runtime/core` source files were modified.