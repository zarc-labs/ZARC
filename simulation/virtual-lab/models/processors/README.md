# Virtual lab processor models

MODEL_SCOPE: documentation-only. This directory contains **no model source at all**,
only this README, and nothing imports it. It is neither integrated into a campaign nor
a candidate implementation; it is a planning record. Recorded in
`../model-scope.json` as `integration: documentation-only` and enforced by
`python -m engineering.tooling.simulation.verify_model_scope`, which fails if a Python
file appears here while the directory is still declared documentation-only.

Candidate virtual processor models for each selected physical processor family.

## Proposed processor models

| Processor family | Candidate virtual environment | Current position |
|-----------------|-------------------------------|------------------|
| ARM Cortex-A53 | QEMU / vendor virtual platform | Candidate validation |
| ARM Cortex-M7 | Renode | Candidate STM32H743ZI model exists |
| ARM Cortex-M3 | QEMU / Renode | Selected fixtures exist |
| ARM Cortex-M4 | Candidate validation required | Not established |
| ARM Cortex-R5 | QEMU / vendor model | Candidate validation |
| RISC-V 32/64 | QEMU / Renode | Selected fixtures exist |

## Status

- **Established**: 0
- **Candidate exists**: 1
- **Selected fixtures exist**: 2
- **Candidate validation**: 2
- **Not established**: 1

## Governing principle

Every selected physical processor must have a corresponding admitted virtual model. The virtual processor must execute the identical binary intended for the physical processor, without recompilation or substitution.

## Limitations

- These are planning entries, not admitted hardware models.
- Processor model fidelity must be validated against physical hardware behavior.
- Timing, cache, memory hierarchy and peripheral accuracy are separate qualification concerns.
- Vendor-specific virtual platforms may be required for certain processors.
