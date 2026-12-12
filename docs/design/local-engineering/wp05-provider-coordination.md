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
worker and displays stage updates. QEMU supports opt-in private local QMP pause/resume
on POSIX. Renode batch pause/resume is refused. Renode accepts a pre-run fixture variant through
native_stimulus ({"variant":"baseline"} or {"variant":"revised"}); QEMU
refuses arbitrary stimulus because its fixture is fixed. The combined-native
profile executes the existing fixed native CAN response via the QEMU guest transform;
no arbitrary runtime injection is admitted.

Reset is supported by step-wise providers. Native reset requires an explicit
fresh output path ({"output":"/new/path"}) and returns to configured state;
restart requires a fresh configuration with a distinct non-existing output path.
Neither is an in-place native VM reset. Failure leaves an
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
the existing logical GraphMaster for trusted provisioned participants. A separate
combined-native profile executes the existing three-provider native Robot campaign,
with explicit Renode virtual, SIL Kit grant and QEMU guest application clock domains.
The profile is not a general shared emulator clock or physical time bridge.

## Trace and remaining limits

| ID | Implementation / limitation |
|---|---|
| ST-043 | Versioned common configuration admission |
| ST-044 | Explicit required capability negotiation |
| ST-045 | Per-session lifecycle dispatch |
| ST-046 | Native runner stage reporting |
| ST-047 | Opt-in QEMU QMP state-confirmed pause/resume; Renode batch refusal |
| ST-048 | Step reset; native fresh-output reset and restart |
| ST-049 | Renode pre-run variant and selected combined CAN response; arbitrary injection refused |
| ST-050 | Failed native state, stage, fresh-output recovery |
| ST-051 | Bounded independent session inventory |
| ST-052 | Studio retained synchronization verifier, logical graph adapter and selected native combined campaign |
| ST-053 | Run/observation identity and distinct clock domains |
| ST-054 | Logical replay and native fixture comparison; exact timing not asserted |

Contract tests include mocked native dispatch and real functional model logic.
Native toolchain and desktop runtime verification remain separate and must not
be represented as passing until actual results are available.


## QEMU opt-in control

On a POSIX host add "pause" and "resume" to the QEMU provider configuration's
required array. This opts into a private Unix-domain monitor and starts the
fixed fixture in QEMU's stopped prelaunch state. Use the Studio pause/confirm
and resume buttons when the execution stage is active. Each request must
receive a successful QMP reply and query-status confirmation; timeout or
disconnection does not imply success. The fixture retains its 30-second
bounded wall-clock completion deadline, including paused time. An
unattended native replay refuses interactive control. The ordinary batch
runner and evidence oracle are unchanged.

## Selected native synchronized execution

Prepare the existing pinned native build inputs described in
simulation/providers/runtime-lockstep/native-campaign.md. Run Studio on a
provisioned POSIX host inside the existing loopback-only network namespace;
the adapter never creates or weakens that isolation. The combined config
contains schema "zarc.studio-combined-native-config/1", source_root,
source_commit, renode (distribution directory), registry (executable),
qemu_binary, output (new outside source/toolchain), repeats (2–4), and timeout
(30–600 seconds). Use the standalone Studio combined-native action or wrap
this config in the common provider envelope with mode "combined-native"
and required ["cross_provider_sync"]. The operation executes the existing
combined Robot suite with distinct output folders, checks native Robot and
UART results, verifies selected input hashes before/after, and compares
logical grant relationships across runs. QEMU time denotes a guest grant,
not emulator time; exact captured timestamp equality is not asserted.
Native binaries/build provenance are selected and hashed, not independently
authenticated. No arbitrary stimulus, native combined pause/reset-in-place,
or general-purpose synchronization is offered.


## Live native ECU and pinned peripheral profiles

The common envelope also admits mode "qemu-live" with configuration fields
ecu (the WP04 live ECU declaration), image, binary, metadata (caller-pinned
build metadata), output (fresh directory), and lifetime_seconds (1–120).
Start opens the actual QEMU instance paused; resume/pause are acknowledged
QMP operations, reset is an acknowledged paused system reset and creates a
new run ID, and stop closes and retains the session report. Use progress
to refresh actual QMP status; an expired or unresponsive instance is marked
failed and closed. sample_ram accepts only address and size within the
declared virtual RAM window. A fresh configuration is required after close
or failure. Independent live ECU processes can remain open together.
No RAM sample is represented as an input stimulus or a measured allocation.

Mode "renode-case-native" uses the WP04 pinned Renode peripheral oracle.
Configuration fields are ecu (the Renode case declaration), image,
source_root, runner, metadata and output. For the admitted GPIO and ADC
cases only, native_stimulus with empty arguments runs the actual fixed
peripheral stimulus script and returns its verified native observations.
Other cases use run_batch. Arbitrary live injection, physical timing, and
Renode batch pause are refused. Native replay supports the case reports
and selected combined grant campaign in addition to the prior fixture
profiles. Tests exercise coordinator dispatch with mock native providers;
native runtime acceptance remains NOT RUN.
