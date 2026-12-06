# Standalone virtual sensor/actuator functional fixture

Scope: synthetic normalized position and command (0–1000), deterministic
100-unit maximum movement per logical tick, feedback quality, dropout, stuck
feedback, latched zero-drive response, explicit recovery and model reset.
This is a candidate application-level behavior fixture, not a physical plant,
hardware driver, register model, production safety mechanism or SENT/PSI5
protocol implementation. No ECU instance is admitted by this experiment.

| Candidate requirement context | Model/firmware | Executable case |
| --- | --- | --- |
| ZARC-ADOPT-007 (feedback quality subset only) | src/model.h, src/main.c | test_dropout_latch_recovery; test_stuck_feedback_and_reset |
| ZARC-ADOPT-006 (functional behavior input only; native interface still missing) | same | test_nominal_and_limits |
| ZARC-PL-012 (candidate build targets, no admission) | CMakeLists.txt, prj.conf, testcase.yaml | zarc.virtual.sensor_actuator.functional |

From repository root, on a host with a C compiler:

```sh
cc -std=c11 -Wall -Wextra -Werror -pedantic simulation/peripheral-models/sensor-actuator/src/main.c -o /tmp/zarc-sensor-actuator
/tmp/zarc-sensor-actuator
```

With the repository's pinned Zephyr 4.2.0 workspace and SDK, plus QEMU
executables for both architectures, run from the configured workspace:

```sh
west twister -T /absolute/path/to/ZARC/simulation/peripheral-models/sensor-actuator -p qemu_cortex_m3 -p qemu_riscv32
```

The same assertions compile as native firmware Ztest cases on the two proposed
boards. Retain the actual Twister report, ELFs, UART logs, tool versions and
revision digests. Native target build and execution are NOT RUN at authoring.
No target is qualified, no acceptance is inferred. Integration with actual
ADC/DAC/PWM drivers, peripheral stimulus, timer/interrupt/ECU topology and
electrical qualification are separate obligations. Logical reset does not
test processor reset or watchdog. Feedback quality must always be interpreted
with its value; zero on dropout is not a measured zero. The latch is solely
a synthetic test policy, not an allocated vehicle safety response.
