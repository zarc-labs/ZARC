# P01 phases 5–7: thermal feedback and logical clock candidate

The existing four physical-target ECU images now include ADC1 channel 15 on
each zone. The selected native service reads a 16-bit measurement and
applies a hysteresis policy: inhibit at 2.2 V, recover at 1.1 V. The runtime
broker drives native GPIO and 20 ms PWM. Existing GPIO edge inputs and CAN FD
segments remain unchanged. Output state, not the demand bit, is exported to
both the peer zone and HPC. No simulator-only application code is used.

The external deterministic plant models two independent normalized thermal
loads. At each one-second logical grant, observed 50% PWM warms by 800 mV;
off cools by 600 mV, clamped to 0..3.3 V. This is a deliberately benign
reference model, not a calibrated physical motor or battery. The Robot
runner injects the resulting ADC voltage, runs the four Renode machines
through a selected virtual-time window, checks actual GPIO and PWM, reads
native UART ADC/demand/output samples, and only then commits feedback.
With the two switches continuously pressed, the seven expected outputs are
on/on/on/off/off/off/on. Thermal feedback therefore changes the real
firmware output without releasing the switch or substituting its logic.

The five-node campaign additionally requires an actual UDP response from
the ARM64 guest for each sequential logical grant. The guest checks both
zone sample minima, accepted observation state and monotonic grant sequence;
exact retries are idempotent. The host cannot issue actuator commands.
An independent verifier checks the seven retained plant records against
the native guest grant markers. No grant can pass with missing, stale or
wrong-state evidence.

Time scope: Renode RunFor advances the common embedded simulation in a
selected window. LED tester observations and setup may advance additional
virtual time. Logical plant/HPC steps are 1000 ms, not an assertion of
exact Renode elapsed-clock equality. QEMU Linux kernel and CPU clocks
advance independently; this is an application-level barrier, not exact
heterogeneous CPU/peripheral lockstep. Full phase 7 clock admission is open.

Status: candidate implementation; execution NOT RUN at authoring.
Only two selected thermal loads and existing switches/LED/PWM outputs
are represented; the full P01 BOM (windows, battery, position, current,
other sensors, electrical and mechanical models) remains open. No safety,
physical or product acceptance or normative SRS edits are implied.
