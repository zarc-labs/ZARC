# WP04 — configurable native ECU candidate

This development layer reuses the existing ARM Cortex-M3 and RV32 QEMU logical
fixture, rather than emulating CPUs in Python. NativeECULab validates distinct
functional ECU identities and NativeECU manages per-instance assignment, execution,
observations and reset. No changes to the functional model or controlled SRS.

| Story | Candidate scope |
| --- | --- |
| ST-032 | Two fixed machine profiles, configurable expected memory windows and logical ports |
| ST-033 | Assign a previously built fixture ELF to one instance |
| ST-034 | Verify externally pinned provider record, ELF, emulator and source identities; retain SDK and Zephyr metadata |
| ST-035 | Validate exact CPU/board/ISA pair and ELF32 machine type |
| ST-036 | Validate ELF load and entry addresses against selected board windows; no dynamic machine resizing |
| ST-037 | Explicit logical button/duty mapping; other channels unavailable |
| ST-038 | Guest-reported main-thread unused stack or unavailable; not total RAM usage |
| ST-039 | Stage unchanged ELF, execute bounded existing QEMU fixture runner, retain capture and JSON |
| ST-040 | CONFIGURED, LOADED, RUNNING, COMPLETED, FAILED; reset enables a fresh launch |
| ST-041 | Distinct independent instances and new per-run output directories; no synchronized execution |
| ST-042 | Explicit functional port bindings; duty percent converted to functional basis points |

Use profiles() to obtain supported profile declarations. Construct NativeECULab
with a list of configuration dictionaries: profile, cpu, board, memory (mapping
region name to [base, size]), functional (existing FunctionalVehicleLab ECU
dictionary), and port_map (each logical port mapped to button, duty, or null).
An instance's assign(evidence_root, source_commit, record_sha256, binary) requires
a prior QEMU provider evidence directory produced by the existing pinned campaign.
The expected record digest must come from the trusted producer. The caller must
trust the local executable and firmware; digest agreement is not authentication.
run(new_output_directory) stages and executes the identical image; reset() discards
the current result and permits a fresh emulator launch, not an in-place hardware
reset. Keep every output directory for review.

This is deliberately limited to the existing fixture oracle. Arbitrary firmware,
Renode integration, additional CPU boards, configurable emulator hardware maps,
actual GPIO/ADC/DAC/PWM/timer peripheral drivers, continuous execution, synchronized
multi-ECU execution, physical correlation, full stack/heap measurements and product
acceptance remain unverified or outside this increment. All ST dispositions remain
open until the applicable native tests and review establish the scope.

Host test: PYTHONPATH=src:. python3 simulation/virtual-lab/tests/test_native_ecu.py

Native test: after the existing QEMU repeated campaign, use its retained ARM and
RV32 build evidence and emulator executables to run the WP04 integration script.
Host fixture tests cannot replace emulator runs.
