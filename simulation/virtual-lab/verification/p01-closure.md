# P01 phases 8–12: candidate closure boundary

Phase 8 adds native bounded fault/log records, maintenance hold, valid CAN
sample timeout and explicit fresh zero-demand rearm. The maintenance test
is executable; native timeout injection, persistence, ECU reset epoch
negotiation, update installation and rollback remain open until target execution.
A native link-disconnection scenario is now defined and required by the scoped
gate. The CAN FD bench binding v2 carries a sender boot epoch and sequence;
old epochs and replays are refused, a higher epoch forces a local hold, and a
subsequent fresh zero is required before rearm. Local UDP observations use
their own increasing sequence, including zero-output hold notifications.
Without a journal-backed sender epoch, a reused epoch cannot distinguish a
reboot from a continuing sender after its sequence exceeds the prior floor.
Such a sender is not qualified for restart reconciliation; the loss hold
still requires a fresh zero before rearm.
Receiver restart floor persistence, authenticated peer identity and native
restart negotiation evidence are still open.

The selected journal implementation now reserves a durable local boot marker
before application start, including boots without subsequent observations.
The optional Zephyr flash variant uses a bounded nonblocking record handoff
and one flash consumer. The optional Linux file variant retains synchronous
storage semantics. Full native flash allocation, persistence timing, peer
restart negotiation and qualified anti-rollback storage remain open.

Phase 9 provides a read-only local browser Studio. While the native plant
campaign writes UART files, run from the repository root:

    python3 simulation/virtual-lab/verification/p01_observations.py --captures build/p01-plant-evidence/hpc --guest build/p01-hpc-evidence/plant-hpc-uart.log --snapshot build/p01-hpc-evidence/studio.json

Open http://127.0.0.1:8765. Captures are refreshed once per second. Missing
data remains unknown; boot markers are historical observations, not live
health attestations. No remote commands, actuator control, or synthetic
telemetry are provided. CI exports a final JSON snapshot.

Phase 10's selected gate validates exact checkout revision, complete fixed
artifact inventories and actual SHA-256 contents, the named passing Robot
cases, native HPC observation oracle and plant grant oracle. Missing or
invalid evidence fails. It is not a cryptographic attestation of the runner
or independent review. The workflow retains raw results and gate output.

Phase 11 deliberately blocks full virtual acceptance even if the scoped
campaign passes. Run the same gate with --require-full to obtain nonzero
exit status until the full BOM, true common clock and remaining SRS
obligations are independently closed. No checkbox or file-presence bypass.

Phase 12 is an offline correlation preparation step, not a physical run.
A responsible lab operator must admit the actual boards, verify memory
mapping and flash layout against the link map, independently establish
ELF/HEX/BIN loaded-memory equivalence, and authorize an isolated low-voltage
bench with suitable instruments. No road vehicle or safety-critical
actuation is authorized. Retain the original virtual build artifacts;
record each actual serial, exact readback at the admitted memory range
(MCU) or installed application bytes (HPC), instrument identity and
calibration, raw measured GPIO/PWM/ADC/CAN/Ethernet traces, and hash each
file. Compare physical traces with the virtual run under the same stimuli,
including timing tolerances approved before measurement. The provided
offline checker validates exact readback byte identity and capture hashes,
not the physical origin of those bytes or waveform equivalence.
Its report intentionally leaves physical acceptance blocked and returns
nonzero even for matched bytes. The example manifest is empty by design.
Physical board equivalence, physical testing, signed review and formal
product acceptance remain NOT RUN.

All new code is a candidate until actual CI execution and review. SRS
5.0.0 and full VHL inventory remain unchanged. No acceptance or qualification
claims follow from source-code additions or test definitions.

The interactive P01 UART page is maintained in [ZARC-Studio](https://github.com/zarc-labs/ZARC-Studio/pull/140). The ZARC command above retains the product observation snapshot without requiring Studio or a browser.
