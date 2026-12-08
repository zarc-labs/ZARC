# Virtual lab peripheral models

Candidate virtual peripheral models for GPIO, ADC, PWM, SPI, I2C, DMA, USB, PCIe, storage and other on-chip peripherals.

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
