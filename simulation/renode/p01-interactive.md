# Interactive native P01 laboratory (Genesis candidate)

This profile extends the existing P01 firmware and provider coordinator; it is
**not** the Genesis zonal deployment. Native execution and verification are
**NOT RUN** at authoring. Requirements/design applicability and independent
normal/refusal regression results remain open for review. The runtime Robot
harness is a command transport, not an acceptance test.

## Admission

Use a trusted, isolated Linux runner with only loopback active and no routes,
a clean exact-revision source checkout, a provisioned Renode distribution,
and the existing P01 network ELF inventory at that same revision. The
existing build scripts produce the inventory; the interactive session does not
compile or install dependencies. Output must be a fresh simple absolute
ASCII path outside the source and simulator directories. The local host owns
the session; do not expose the protocol to untrusted callers or the network.

The actual P01 nodes are `front`, `rear`, `body`, `power`. The two CAN FD
segments and selected embedded Ethernet switch use the existing P01 native
topology. This profile does not boot the HPC or alias these four roles to
`hpc`, `front-left`, `front-right`, `rear-left`, `rear-right`, `cabin`.
The separately provisioned P01 QEMU/HPC batch and combined native providers
are unchanged. Genesis requires its own executable profile and bindings.

## Studio integration

Use `engineering.simulation.provider_coordinator.ProviderCoordinator` in a
trusted local Python host, or launch a persistent child with
`PYTHONPATH=<checkout>/src python -m engineering.simulation.p01_interactive_cli`.
The CLI exchanges bounded newline-delimited JSON messages over stdin/stdout.
The local host, not the browser, supplies all paths, authorizes requests,
owns the child, and serializes operations. No arbitrary monitor commands,
TCP port, or shell strings are exposed.

Configure a session with:

```json
{
  "schema": "zarc.studio-provider-config/1",
  "mode": "p01-renode-live",
  "configuration": {
    "source_root": "/provisioned/zarc",
    "source_commit": "<exact 40-character commit>",
    "renode": "/provisioned/renode",
    "output": "/private/new-p01-run",
    "lifetime_seconds": 600
  },
  "required": ["start", "step", "native_stimulus", "inject_fault", "restore_fault", "stop"]
}
```

Coordinator methods: `configure(session_id, config)`,
`operate(session_id, operation, arguments)`, `observe(session_id)`,
`remove(session_id)`, `close()`. For a live refresh invoke `progress`
with no arguments. The CLI wraps these with
`{"schema":"zarc.p01-interactive-request/1","request_id":"r1","action":"configure","arguments":{"session_id":"p01","config":...}}`.
Actions are capabilities, configure, operate, observe, remove. Observe performs
a live progress refresh. Responses contain schema
`zarc.p01-interactive-response/1`, request_id, ok, result and error.

| Operation | Arguments | Scope |
|---|---|---|
| start | {} | Boot four exact P01 ELFs, wait for real native UART ready markers, return PAUSED |
| step | {} | One requested one-second Renode RunFor, capture complete actual UART records and verify GPIO enable |
| native_stimulus | {node_id: body, port: button, value: true} | Actual GPIO Press/Release; returns monitor acknowledgement, not application response |
| inject_fault | {node_id: front, fault: can-disconnect} | Actual Renode CAN endpoint disconnect |
| restore_fault | {node_id: front, fault: can-disconnect} | Actual Renode CAN endpoint reconnect |
| progress | {} | Refresh process status; no time advance |
| stop | {} | Close capture backends, exit native harness, retain report and capture hashes |
| reset | {output: /private/new-run} | Fresh configuration after stop/failure, no evidence overwrite |
| restart | {configuration: ...} | Fresh admitted configuration and output |

PAUSED means waiting for the next operator-requested grant, not continuous
execution or a QMP state. No resume, pause, arbitrary signal mapping, ECU reset,
OTA, shared HPC clock or physical timing capability is advertised.

The provider observation is `zarc.studio-provider-observation/1`; its
`provider.provider_observation.native` is the latest bounded snapshot.
Inspect `samples` (native UART and independently checked LED enable),
`uart_delta`, `lifecycle_delta`, `uart_capture`, and
`confirmed_can_commands`. The latter reports completed monitor operations only,
not inferred network health. A disconnected endpoint can yield no fresh
sample; unavailable samples must never be shown as live values. Recovery is an
observed firmware event, not implied by reconnect. The requested-grant clock
excludes boot/tester time and is not measured physical or synchronized time.
The two thermal model inputs are updated from a fresh native enable and
matching ADC observation using nominal model duty; missing/mismatched samples
do not advance that plant. This is not a PWM measurement or a full vehicle
plant. Raw per-role UART and operation journal remain in the private output.
Successful harness shutdown retains digests, not a qualification verdict.

A candidate operator sequence is start, set body and power buttons, step,
disconnect front CAN, step repeatedly, observe lifecycle/diagnostic events,
reconnect, release body demand, step, observe rearm, stop. Do not prescribe
or claim any response before running against the compiled firmware. The
existing independent gates and P01 native campaigns must still be executed.
