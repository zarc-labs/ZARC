# Virtual lab peripheral models

Candidate virtual peripheral models for GPIO, ADC, PWM, SPI, I2C, DMA, USB, PCIe, storage and other on-chip peripherals.

## Scope designation

MODEL_SCOPE: behavioural-approximation, not protocol-conformant.

The two Python files here (`can.py`, `gpio.py`) are host-side behavioural
stand-ins. They are **not** protocol providers and are not protocol-timing
evidence. Recorded divergences for the CAN stand-in:

| Aspect | This module | CAN 2.0A / ISO 11898-1 |
| --- | --- | --- |
| Error counters | one `error_count` | separate TEC and REC |
| Error-passive above | 10 | 128 |
| Bus-off above | 20 | 255 (after 256) |
| Bus-off recovery | instant relabel via `clear_errors` | 128 sequences of 11 recessive bits |
| Access control | immediate copy fan-out | non-destructive bitwise arbitration |
| Bit timing / sample point / bus load | absent | normative |
| Payload limit | unenforced | 8 bytes (64 with CAN FD) |
| `bitrate`, `timestamp` | stored, never used to advance time | normative |

`simulation/virtual-lab/verification/test_protocol_validation.py` exercises these
stand-ins and is a model-level consistency suite, not protocol conformance. The
integration status of this directory is declared in
`simulation/virtual-lab/models/model-scope.json` and checked by
`python -m engineering.tooling.simulation.verify_model_scope`.

## Proposed peripheral categories

| Peripheral | Candidate virtual environment | Current position |
|-----------|-------------------------------|------------------|
| GPIO / ADC / PWM | Renode | Selected tests exist |
| SPI / I2C | Renode | Selected mock peripheral tests |
| DMA / Cache / MPU | Processor-specific models | Incomplete |
| USB / PCIe / Storage | QEMU and device models | Partial |

## Status

- **Selected tests exist**: 2
- **Partial**: 1
- **Incomplete**: 1

## Governing principle

Virtual peripherals must present the same register interface and behavior as the physical peripheral, so that the target firmware driver executes without modification. Peripheral stimulus and observation must be externally controllable for closed-loop scenarios.

## Limitations

- Peripheral model fidelity varies by simulator and device.
- Timing accuracy, interrupt latency and DMA behavior require separate validation.
- Some peripherals may require vendor-specific models not available in open-source simulators.
