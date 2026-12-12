# WP05 — Simulator provider coordination

The local Studio **Provider coordination** tab and
`engineering.simulation.provider_coordinator.ProviderCoordinator` use the
same bounded session manager. The original single-session facade remains
compatible. A local owner explicitly selects trusted configuration and output
paths. No hosted execution, remote control, physical timing or acceptance is
asserted.

## Common configuration

```json
{
  "schema": "zarc.studio-provider-config/1",
  "mode": "functional",
  "required": ["step", "schedule"],
  "configuration": {
    "ecus": [{"id": "body", "isa": "arm", "memory_bytes": 65536,
              "peripherals": {"lamp": "gpio"}}]
  }
}
```

Other modes reuse the exact configuration fields in ProviderSession.configure.
Use the inventory to inspect admitted capabilities; negotiation rejects any
unsupported required operation. Operations are enumerated, with arguments
validated before dispatch. Multiple sessions do not share a clock. Native
progress is actual runner-stage entry, not estimated completion percentage.
Native batches are synchronous in the coordinator; the desktop runs them in a
worker and displays stage updates. No native pause/resume is available in the
current batch adapters. Renode accepts only a pre-run fixture variant through
native_stimulus ({"variant":"baseline"} or {"variant":"revised"}); QEMU
refuses stimulus because its fixture is fixed. No runtime injection is claimed.

Reset is supported by step-wise providers. Native restart requires a fresh
configuration with a distinct non-existing output path. Failure leaves an
explicit failed state and stage; no successful evidence is manufactured.

Observations carry a session ID, run ID and monotonic observation revision
within a run. Logical ticks, recorded sequence and provider-native domains
are distinct; native absolute time is unspecified in this envelope. A reset
or restart creates a new run identity.

## Replay and synchronization

The coordinator offers logical comparison of two functional or digest-pinned
recorded runs, and two native fixture executions into distinct fresh output
directories. Native comparison checks firmware/provider identity and ordered
logical observations, not exact timing. Renode's existing report does not
independently pin its toolchain or source revision; do not infer authenticity.

Studio exposes retained Renode/SIL Kit synchronized-campaign verification with
externally supplied commit and manifest digest. The local adapter also exposes
the existing logical GraphMaster for trusted provisioned participants. Neither
is a live Renode/QEMU shared-clock bridge.

## Trace and remaining limits

| ID | Implementation / limitation |
|---|---|
| ST-043 | Versioned common configuration admission |
| ST-044 | Explicit required capability negotiation |
| ST-045 | Per-session lifecycle dispatch |
| ST-046 | Native runner stage reporting |
| ST-047 | Explicit native pause/resume refusal; no supported adapter |
| ST-048 | Step reset; fresh native configuration restart |
| ST-049 | Renode pre-run variant selection; live injection unsupported |
| ST-050 | Failed native state, stage, fresh-output recovery |
| ST-051 | Bounded independent session inventory |
| ST-052 | Studio synchronized capture verification and logical graph adapter; live cross-provider sync unsupported |
| ST-053 | Run/observation identity and distinct clock domains |
| ST-054 | Logical replay and native fixture comparison; exact timing not asserted |

Contract tests include mocked native dispatch and real functional model logic.
Native toolchain and desktop runtime verification remain separate and must not
be represented as passing until actual results are available.
