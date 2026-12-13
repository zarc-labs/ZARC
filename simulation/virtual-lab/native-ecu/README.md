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

## Expanded native management

The fixture API above remains compatible. The live QEMU API in
`engineering.simulation.native_ecu_live` admits trusted compatible ELF32/ELF64
images with caller-pinned build and emulator metadata, without requiring the
fixture UART oracle. ARM Cortex-M3/M4 and RV32/RV64 machine candidates are
explicitly selected. RISC-V RAM is actually configured at launch (32/64/128/256
MiB); ARM maps remain fixed. ELF admission does not establish ISA-extension or
board compatibility by itself. M4 and RV64 profiles require native execution
qualification. Use LiveECULab for distinct identities and LiveECU as a context
manager: assign, open (paused), resume, pause, sample_ram, reset, resume, close.
Each instance has its own local QMP endpoint and bounded UART capture; reset is
an acknowledged emulator system reset, not proof of guest recovery. Samples are
actual paused virtual physical RAM snapshots, not total memory usage or physical
observations. The provider does not expose arbitrary monitor commands or external
networks. No time synchronization or live peripheral-equivalence claim.

`engineering.simulation.native_ecu_renode.RenodeECU` assigns a pinned compatible
STM32H743 ELF to an explicit native GPIO, ADC voltage, PWM duty, watchdog or timer
smoke case. It stages the unchanged image, exact source-commit board description
and Robot suite in a new directory and checks upstream platform model identities
and the exact native Robot report. Port mappings identify which existing case
oracle is relevant, not a generic continuous interface. The DAC extension below adds a scoped digital model. The adapter does not replace the existing Renode build or matrix
workflows. All new code remains development SIL; no physical, production or
independent acceptance claim. QEMU QMP reference:
https://www.qemu.org/docs/master/interop/qemu-qmp-ref.html .

Host regressions: `PYTHONPATH=src:. python3 simulation/virtual-lab/tests/test_native_ecu_live.py`.
The existing QEMU campaign workflow additionally starts two independent live
sessions and exercises pause, resume, reset, RAM sampling and cleanup. The
Renode workflow additionally exercises the new case adapter with the unchanged
smoke image. All new execution results remain unverified until observed.

## Native DAC and mixed-provider fleet

The STM32H743 pinned Renode model marks DAC1 at 0x40007400 but lacks a DAC
peripheral. The ZARC extension adds a scoped channel-one, 12-bit, non-triggered
output register model. Native Zephyr firmware uses the upstream DAC driver to
write 0, 2048 and 4095; a Robot test independently reads the modeled DOR1 register,
checks that the invalid value is refused and retains TSV observations. The model
is not an analog circuit, does not emulate voltage accuracy, calibration,
settling time, trigger/DMA modes or other channels, and requires native testing.
Sources: ST RM0433 chapter 26; Zephyr v4.2.0 DAC driver and H7 DTS; Renode v1.17.1
STM32H7 platform and PythonPeripheral API. The model and firmware are new ZARC
MIT implementation, not copied vendor driver source.

The Renode case adapter now returns explicit retained logical values for GPIO
and DAC, native guest-asserted ADC counts, scoped PWM timing assertions and
watchdog/wake observations. DAC raw 12-bit values are converted to the functional
16-bit range; nominal PWM duty and wake sequence are not fabricated measurements.
Unsupported channels remain unavailable. NativeECUFleet combines QEMU fixture,
QEMU live and Renode case ECUs in a single identity inventory. It supports
independent parallel batch execution with bounded workers and separate output
paths. Its clock remains independent provider time, not lockstep.

Host-only DAC model tests passed locally with no retained artifact of that run recorded
in-tree, on the exact model and test blob IDs
00ae36833306e9507f30c735ba7a9f774ab5d1ae and
e3ddea0ec530463d75fe072ca82d98d22278d6f0 (2 tests). Those blobs pin the sources that were
read, not the output of the run. Native firmware/model behavior
is not verified by those tests. The dedicated WP04 workflow builds and runs
GPIO, ADC, DAC, PWM and watchdog cases, retaining per-case outputs even on failure.

## Configurable integrated native IO scenario

The `io-control` Renode case binds six channels (GPIO button/LED, ADC1 input,
DAC1 output, PWM LED and guest timer) to a single Cortex-M7 firmware image.
A caller can supply 1–16 ordered JSON steps using `--scenario` with run-renode.py.
Each step contains exactly `button` (0/1), `adc_uv` (0/1650000/3300000),
`dac_code` (0–4095), `pwm_bp` (0/2500/5000/7500), and `timer_ms` (10–500).
These are scoped supported model domains, not unrestricted hardware ranges.
Renode injects GPIO and ADC stimuli, passes numeric DAC/PWM/timer commands over
UART, and independently checks modeled GPIO, DAC output register and PWM LED.
The guest executes the Zephyr GPIO/ADC/DAC/PWM drivers and kernel timer, reports
actual ADC counts, elapsed guest milliseconds and available unused stack space.
The host checks ordered raw UART against the immutable plan, retains both hashes,
and distinguishes commanded PWM with waveform assertions from a measured duty.
A reset and new run may use the same firmware with a newly constructed ECU
configuration; no recompilation is needed for different admitted scenarios.
Run the pinned WP04 native workflow to establish actual execution. Host tests use
synthetic UART markers only; physical equivalence and acceptance remain NOT RUN.
