# Portable simulator checks — candidate only

## What "provider" means in this directory

MODEL_SCOPE entries below are `behavioural-approximation, not protocol-conformant`
where marked. "Provider" here names the host-side provider-session seam
(`src/engineering/simulation/provider_session.py`) that a check is exercised
through. It does **not** mean a protocol stack, a protocol-conformant controller
model, or a source of protocol-timing evidence.

| Component | What it actually is | Protocol timing modelled |
| --- | --- | --- |
| `flexray/` (`zarc-flexray-event-probe`) | SIL Kit event-injection fixture feeding the C++ observer adapter | None — 1 ms SIL Kit step grid, synthetic `cycleCount`, no cycle/macrotick, slot schedule, startup or PHY |
| `silkit/`, `qemu/`, `lockstep/`, `runtime-*/` | Time-grant and co-simulation feasibility probes | Logical grant quantisation only |
| `verify_vss*.py` | Signal-catalogue mapping checks against the pinned VSS catalogue | None |

Scope details for the FlexRay fixture are in the block comment at the top of
`flexray/main.cpp` and in
[../vehicle/flexray-silkit.md](../vehicle/flexray-silkit.md).

## Candidate checks

The virtual vehicle test uses the same candidate logical functions across providers. QEMU executes the identical C logical
payload-validation and lighting command functions on Zephyr's Cortex-M3
evaluation model, not the H743ZI board. It compares all six logical outputs
and rejects malformed bytes. It records QEMU version, ELF hash, static section
sizes and main-thread stack unused bytes if available; no system-wide RAM
headroom or performance threshold is asserted.

Two actual SIL Kit 5.0.8 coordinated participants share 1 ms simulation
grants through a local registry. One intentionally delays completion; the
fast participant must never advance past a grant whose predecessor has not
completed. This is a coordinated-time feasibility probe, NOT an implementation
of synchronized Renode-to-SIL Kit time or FMI orchestration.

The VSS 5.0 mapping validates the standard boolean actuator path
Vehicle.Body.Lights.Beam.Low.IsOn using the pinned upstream catalog and
official vss-tools 5.0. The output is a **simulated command projection** of
the bench fixture, never an assertion of a real vehicle lamp or an authority
to actuate anything. Bench PWM command stays private. Full catalog/profile
admission and licensing review remain open.

All jobs must actually pass before development claims are made. The active requirements revision is pending approval; architecture approval and product acceptance remain outstanding.
