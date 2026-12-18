# Parallel virtual peripheral experiments

Candidate feasibility only; acceptance NOT RUN. All images target Zephyr v4.2.0
nucleo_h743zi and run on the Renode v1.17.1 STM32H743 model with explicit board
pin mapping. The images are separate native test applications, not a single
integrated ZARC product. Each ELF is eligible for later identical-image comparison
only after physical board admission. No real network, external actuator or target
hardware is connected.

## Evidence retention

Every hosted run number in this file (47445354965, 47449360810, 47450467935 and the
job inside it) is a GitHub Actions reference. None of their logs, Robot results or
firmware artifacts is retained in this repository, and except for the single binding
declared under "Post-integration corrections", the source revision each ran from was not
recorded when the note was written. Treat those numbers as a historical narrative of
failures and partial results, never as reproducible evidence. The controlled register is
`simulation/evidence-claims.json`; the enforcing gate is
`src/engineering/tooling/simulation/simulation_evidence_claims.py`, and
`docs/verification/emulator-evidence-scope.md` states what remains unproven.

| Job | Actual oracle | Limits |
| --- | --- | --- |
| gpio | independently observed LED changes, ordered UART records, second node remains unchanged until its own input | no timing or electrical claim |
| pwm | native driver calibration and observed red LED high/low | no calibrated duty cycle or frequency claim |
| watchdog | application prints feed sequence, stops feeding, boots again | no physical reset time |
| can | three received native classic-CAN loopback counters | not CAN FD framing, arbitration or physical bus |
| adc | pinned upstream ADC API suite reports successful completion | no injected voltage oracle, ADC calibration or accuracy claim |
| ethernet | two isolated virtual machines exchange and compare echo payload | provisional PHY, no external traffic, TSN or physical link validation |

Retained observation artifacts: the gpio, dac and adc-voltage fixtures append one row per
UART-asserted record to `build/matrix-evidence/<case>-observed.tsv` in the run output directory,
and the native case reporter derives its reported samples from that digested file. Every reported
observation record names the artifact that carries it, and the reporter refuses a record whose
artifact is absent, outside the admitted location, or no longer digests to the recorded value. A
Robot PASS is an oracle outcome, never value provenance: pwm-duty, smoke and watchdog report
`samples: null` alongside the assertion they retain, bound to the digested Robot report. A case
that did not execute therefore cannot report plausible-looking captured counts. No physical
voltage, duty cycle or reset timing is implied by any of these records.

GPIO telemetry is an illustrative sequence, not a stable twin schema. Actual
timestamped VSS signal mapping, deterministic time/seed replay, independent evidence
packaging, CAN FD multi-node exchange, ADC controlled stimulus, flash/RAM footprint,
PWM duty-cycle oracle, fault/recovery scenarios beyond watchdog, and physical
correlation remain separate increments. No requirement acceptance is inferred.

Research references:
- [Zephyr H743ZI v4.2.0 board DTS](https://github.com/zephyrproject-rtos/zephyr/blob/v4.2.0/boards/st/nucleo_h743zi/nucleo_h743zi.dts)
- [Renode STM32H743 model](https://github.com/renode/renode/blob/v1.17.1/platforms/cpus/stm32h743.repl)
- [Renode STM32H7 common model](https://github.com/renode/renode/blob/v1.17.1/platforms/cpus/stm32h7.repl)
- [Related H753ZI upstream model tests](https://github.com/renode/renode/blob/v1.17.1/tests/platforms/nucleo_h753zi.robot)
- [Renode testing API](https://renode.readthedocs.io/en/latest/basic/renode-testing-api.html)

Related H753 results are design references, not H743 results. Upstream Zephyr
sample applications and ADC suite are built from the pinned workspace, not copied
into ZARC. License admission remains pending. Model register defaults for Ethernet
are provisional and must be compared to the exact board revision. Matrix fail-fast
is disabled; a failed test remains a failure and artifacts are retained when possible.

## Additional matrix increments

- can-network: native classic CAN non-loopback firmware on two H743 machines connected to an isolated Renode CAN hub; both must observe peer traffic.
- canfd: native CAN FD loopback verifies a 64-byte payload; no physical bit timing or multi-node FD claim.
- flash: erase/write/read/erase the dedicated storage partition on virtual hardware; never run on a physical board without explicit erase permission. Not a wear/endurance or retention test.
- SDK installation uses direct versioned assets with checked SHA-256 rather than rate-limited release listing. Provenance records the resolved manifest and actual checked-out revisions, marking uninstalled projects.

All new checks are unverified until their actual CI results pass.

## Evidence replay

GPIO Robot asserts the UART marker and actual LED state before writing each TSV
observation. The host replay rejects missing, additional, reordered and mismatched
observations. JSON and a standalone HTML table are generated from these assertions
and retained alongside CI evidence. They are not raw UART, timestamped VSS data,
independent acceptance, or a full 3D twin. ELF section reports are build footprint
inputs, not proof of dynamic RAM headroom. Host replay tests use explicit synthetic
inputs; SIL execution is needed before the actual replay artifact can be claimed.

## I2C and explicit model limitations

I2C1 uses the stock board pin mapping and a Renode mock target at 0x42. The
firmware must match both bytes. This is a declared mock, not a sensor model or
bus electrical validation. SPI1 is enabled on the physical candidate board but
the pinned common STM32H7 model declares SPI4 and QSPI, not SPI1. Do not silently
substitute SPI4 for SPI1; a reviewed SPI1 model addition or different admitted
configuration is required. The pinned H7 ADC implementation declares 19 channels
and can be incompatible with channel 19 used in Zephyr internal-reference
calibration; review the model and actual CI logs before choosing a workaround.

References: [pinned ADC class](https://github.com/renode/renode-infrastructure/blob/137582ff0564c25f0bf3ea24870018c87a66f88c/src/Emulator/Peripherals/Peripherals/Analog/STM32H7_ADC.cs), [testing API](https://renode.readthedocs.io/en/latest/basic/renode-testing-api.html).

CI triggers use pull requests and explicit manual dispatch to avoid duplicate
push/PR jobs. A newer run for the same PR cancels the superseded run, not other
matrix cases in the current run. No claim is made from canceled executions.

## Watchdog failure disposition

Run 47445354965 reported "Watchdog install error". The upstream sample requests
a second timeout after boot initialization because it sets WDT_DISABLE_AT_BOOT=n.
Zephyr's STM32 IWDG driver rejects an already installed timeout. The replacement
fixture explicitly disables initialization at boot, installs once, feeds five
 times and requires a fresh boot marker after starvation. It logs error codes;
no reset time or physical behavior is claimed. See [driver](https://github.com/zephyrproject-rtos/zephyr/blob/v4.2.0/drivers/watchdog/wdt_iwdg_stm32.c).

## Additional exact-target experiments

- SPI1 extension uses the real H7 register model at the address and IRQ in the
  pinned Zephyr DTS, registered to the existing SPI1 RCC alias. This is a candidate
  model extension, with an explicit mock response, not a physical sensor or a
  proven chip-select or DMA implementation. No silent SPI4 substitution.
- ADC-voltage supplies 0, 1.65 and 3.3 V to the pinned model's channel 15,
  compares exact 16-bit simulated counts, not physical accuracy or calibration.
- PWM-duty attempts to measure 20 ms period / 50% duty against virtual time
  and model output. Does not establish physical timing.
- CAN FD peer fixture uses two virtual ECUs on a local CAN hub, non-loopback,
  verifying full 64-byte payload on both nodes. No real-world bus connection.

Every new test is pending CI. A failing model experiment remains a failure;
these additions do not resolve all fidelity, electrical, or qualification gaps.

## Integrated runtime and SIL Kit experiments

Integrated fixture uses one native H743ZI image to read GPIO and ADC, command GPIO
and PWM, and emit timestamped USART3 telemetry. Two isolated executions save raw
UART with immediate flush. The host rejects malformed or inconsistent observations,
compares the exact logical sequence and generates an interactive offline 3D-style
vehicle visualization. This is a bench visualization, not actual vehicle state;
only observed GPIO is independently asserted in this combined test. ADC counts
and commanded PWM are logged, and separate PWM tests attempt independent timing.
Private signal identifiers are provided in bench-signals.vspec, not represented
as standard VSS catalog signals; full VSS tool validation remains pending. Replay
compares logical state only, not exact timing or full emulator determinism.

SIL Kit candidate integration uses a dedicated ephemeral Linux vcan interface,
Renode SocketCAN bridge, Vector adapter pinned at 417268f4, SIL Kit 5.0.8 package
with verified checksum, and Vector's echo participant. Firmware must receive a
transformed four-byte response, not merely see a running process. If the hosted
runner lacks vcan or dependency compatibility, the job fails explicitly. No
physical network connection, time-sync contract or distributed FD claim. Sources:
[Renode SocketCAN](https://renode.readthedocs.io/en/latest/host-integration/can.html),
[Vector vcan adapter](https://github.com/vectorgrp/sil-kit-adapters-vcan),
[COVESA extensions](https://covesa.github.io/vehicle_signal_specification/extensions/).

Physical comparison, independent acceptance, fully integrated ZARC runtime,
real-time twin streaming and full synchronized SIL Kit remain separate from this
bounded experiment. All new tests require actual execution results.

## Ethernet failure disposition

Run 47445354965 built both images, but the client logged IPv6 TCP connection
refusal (111) and stopped before the payload oracle. The revised test starts
only the server and waits for both TCP listener markers from Zephyr 4.2.0 before
creating the client. This addresses the readiness race hypothesis without
relaxing the payload criterion; the fix still requires a passing run. The
separate host evidence workflow executes parser tests without installing the
embedded SDK. Failed simulator log files are preserved alongside Robot results.

## Post-integration corrections

The integrated source was merged into main as `9e6e7239995d88e165051017489410f5c2741d06`
after required CodeQL and
requirements verification passed. Combined CI 47449360810 at that revision confirmed 13 of 16
peripheral jobs passed, with SPI and watchdog failed and Ethernet still running
at the review checkpoint. SPI returned -EINVAL before moving bytes. The Zephyr
board PLL1_Q is 480 MHz and the SPI divider range cannot produce the original
1 MHz request. Request 4 MHz (driver selects a supported divider); retain exact
response comparison and enable driver diagnostics. For watchdog, the native
firmware already installs, feeds and starves successfully, but the second boot
was not observed. Set Cortex-M initial vector table explicitly to the physical
flash base, require the model's watchdog expiry log AND the subsequent native
boot marker. No manual reset or synthetic success is introduced. This is a
candidate correction; the revised jobs must pass before closure.

<!-- zarc-evidence-binding: verify-renode-peripherals-47449360810 -->
Evidence status of the run named above: RETAINED EXTERNALLY - NOT REPRODUCIBLE IN-TREE.
The job logs and artifacts live only in the hosted Actions run
<https://github.com/zarc-labs/ZARC/actions/runs/47449360810> for workflow
`.github/workflows/verify-renode-peripherals.yml` at revision
`9e6e7239995d88e165051017489410f5c2741d06`; no artifact digest from it is recorded in
this repository, so the 13-of-16 figure is a historical report and not in-tree evidence.
`simulation/evidence-claims.json` carries the binding that
`src/engineering/tooling/simulation/simulation_evidence_claims.py` checks.

Sources: [SPI driver](https://github.com/zephyrproject-rtos/zephyr/blob/v4.2.0/drivers/spi/spi_ll_stm32.c), [board clock](https://github.com/zephyrproject-rtos/zephyr/blob/v4.2.0/boards/st/nucleo_h743zi/nucleo_h743zi.dts), [watchdog model](https://github.com/renode/renode-infrastructure/blob/137582ff0564c25f0bf3ea24870018c87a66f88c/src/Emulator/Peripherals/Peripherals/Timers/STM32_IndependentWatchdog.cs).

## Ethernet oracle correction

PR #321's run 47450467935/job/145450627886 reached 59,000 compared TCP
responses on each of IPv4 and IPv6, but failed because the oracle waited for
"Received and compared", a debug message gated by PRINT_PROGRESS. In pinned
Zephyr v4.2.0 echo_client/src/tcp.c, compare_tcp_data rejects incorrect length
or bytes before incrementing the counter; the info-level "Exchanged ... packets"
marker is printed every 1,000 successful complete responses. The revised Robot
oracle separately requires a nonzero thousand-count marker for IPv4 and IPv6.
No success is claimed for the previous failed Robot execution. The fresh test
must pass. [Pinned source](https://github.com/zephyrproject-rtos/zephyr/blob/v4.2.0/samples/net/sockets/echo_client/src/tcp.c).

## DAC1 register model candidate

The pinned H7 model has only a tag for DAC1. The ZARC extension implements
channel-one 12-bit non-triggered output register transfer and read-only DOR1
at the board address. The exact Zephyr DAC driver firmware and Robot register
oracle check three output codes and rejection of an out-of-range API value.
Run via `simulation/renode/lab.py --case dac` with the usual pinned tool arguments,
or the configurable Renode ECU adapter. This is native CPU access to a scoped
virtual digital peripheral model, not analog output voltage or timing validation.
Host script regression does not establish native execution. Acceptance NOT RUN.

## silkit.robot gating disposition (M-02, 2026-12-18)

`silkit.robot` is deliberately DEFERRED, not silently unlisted: it needs a
pre-created host vcan link plus an AF_CAN-capable (CAP_NET_RAW) renode-test
process inside the same network namespace as a running SIL Kit registry, and
every registry-provisioning job today drops to an unprivileged runuser without
vcan provisioning or a peer injector; the `silkit` case is also absent from
`simulation/renode/lab.py` PERIPHERALS and its expected
`build/renode-matrix/silkit` image is never built by any workflow. The full
reason is recorded in `simulation/lab-suite-gating.json` and enforced by
`tests/simulation/test_lab_suite_gating.py`. The suite stays on disk unchanged.
