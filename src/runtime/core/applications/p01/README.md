# P01 native controller integration candidate

Phase 1 incremental target application: physical Zephyr nucleo_h743zi
board configuration, existing C runtime, typed observation codec, lifecycle
and owner queue. The native GPIO input is sampled by the serialized owner.
A validated event invokes the lighting service and the runtime-mediated
resource broker drives the actual GPIO and PWM device drivers. No emulator
API is present in the firmware. The loop remains active for repeated inputs.

Build using the repository's pinned Zephyr 4.2.0 and SDK 0.17.2 environment:

    west build -p always -b nucleo_h743zi /path/to/ZARC/src/runtime/core/applications/p01 -d /path/to/ZARC/build/p01

From the repository root with Renode 1.17.1 and Robot dependencies:

    renode-test --results-dir build/p01-results simulation/renode/p01-runtime.robot

The existing Renode workflow builds once, records ELF/BIN/HEX hashes and
configuration, loads that same ELF and observes GPIO/PWM via the simulator.
Physical image loading and ELF/flash memory equivalence remain unverified.
The scoped Robot test checks startup, resource refusal in firmware, repeated
switch events, actual output pin state and selected PWM duty.

Status: candidate implementation; execution NOT RUN at authoring.
The 100 ms limit is a selected bench policy, not a production deadline.
No complete vehicle topology, CAN FD integration, safety qualification,
product acceptance or physical flashing authorization is established.
No SRS text or normative identifiers are changed. Applicable controlled
requirements require separate exact-criterion trace review.
