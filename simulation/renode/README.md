# Renode virtual prototype — candidate SIL test

Start the [virtual hardware lab](virtual-lab.md) to run isolated native smoke, peripheral and four-node vehicle campaigns from one command.

Status: proposed virtual-only feasibility increment; acceptance NOT RUN, C0 unchanged.
The candidate physical target in DD-009 is STM32H743ZI Nucleo-144. This increment
uses Zephyr's exact `nucleo_h743zi` target with Renode's upstream STM32H743 SoC
model, not a different MCU, and builds one ELF for virtual and subsequent physical
execution. The SoC model is not a complete board/electrical replica. No physical
procurement, deployment, architecture approval or LAB acceptance is authorized.
H0 Python engineering input check (#315/#316) remains independent and unchanged.

## Configuration and run

Candidate pins: Zephyr v4.2.0, SDK 0.17.2 (arm-zephyr-eabi), Renode v1.17.1.
The Linux x86-64 portable archive is verified against the upstream release digest
in CI. Dependencies remain subject to owner review (ARC-025); no upstream code
is vendored. See the [Renode platform model](https://github.com/renode/renode/blob/v1.17.1/platforms/cpus/stm32h743.repl)
and [Zephyr target](https://github.com/zephyrproject-rtos/zephyr/tree/v4.2.0/boards/st/nucleo_h743zi).

From an initialized Zephyr workspace with the pinned SDK and Renode installed:

```sh
west build -p always -b nucleo_h743zi /path/to/ZARC/simulation/renode/firmware -d /path/to/ZARC/build/renode
cd /path/to/ZARC
renode-test --results-dir build/renode-results simulation/renode/smoke.robot
```

Install the Robot dependencies from the pinned Renode distribution's
`tests/requirements.txt`. CI performs setup, build, hash capture, test and artifact
upload. Failure is a failure, never an accepted result. No emulator-specific
firmware overlays are used. If the stock target cannot boot, record the gap;
do not silently switch boards or patch firmware for the emulator.

## Evidence scope

| Test | Observable | Link to proposed feasibility work | Limits |
| --- | --- | --- | --- |
| SIL-BOOT-01 | actual ELF boots and prints a unique marker on USART3 | FE-004 virtual precursor | no physical boot-time claim |
| SIL-CODEC-01 | fixed 32-bit little-endian fixture round trips and truncated input rejected | FE-005 virtual precursor | illustrative fixture, not a ZARC normative contract |
| SIL-SCHED-01 | three scheduled wakeups produce ordered markers | FE-004 virtual precursor | no deadline/jitter or real-time acceptance |

The Robot test uses the same board ELF that can later be flashed after admission.
Collect exact ELF hash, source commit, tool versions, west manifest, board config,
test log and Robot results. Preserve evidence labelled SIL; failures remain visible.
Map model support explicitly before adding peripheral tests: UART and CPU exercised
only if CI passes; GPIO, ADC, PWM, watchdog, CAN FD and Ethernet are NOT RUN.
Electrical behavior, power, EMC, transceivers, silicon errata, cache/DMA interference,
physical 10 ms deadlines, 24-hour observation, headroom and safety claims remain
unproven. No requirement acceptance is inferred from this smoke test.

Next increments after scope review: shared scenario contract and physical adapter,
peripheral-specific checks, target-generated evidence and host verifier (FE-006),
then matched virtual/physical measurements with predefined tolerances per ARC-014.
Do not merge until the applicable review/authorization gate is recorded.
