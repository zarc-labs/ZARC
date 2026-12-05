# Four-ECU visualization increment

Read-only local SSE service streams each actual native UART capture with
explicit device-local clock domain, role, variant, lifecycle and quality.
No global device-time order is inferred from host polling. It displays a
stylized vehicle's body command, not actual lamp feedback, with all four
ECU observations and gateway rejection. Disconnect and completed captures
invalidate the live presentation. Only loopback is bound, no commands accepted.
Each native CI variant compares the delivered stream with all four complete
raw UART files; prior body stream and exchange envelope remain unchanged.

Start locally before the matching native scenario:

```sh
python -m engineering.simulation.multi_telemetry build/vehicle-evidence/a baseline --live
```

Open http://127.0.0.1:8767/. Remove --live for explicitly recorded replay.
The view is a bounded laboratory visualization, not a complete vehicle
digital twin, authenticated production endpoint, or physical measurement.

Live capture delivery is buffered per ECU: a complete validated role capture must be stable across successive reads before delivery. This is not immediate per-line streaming or a synchronized clock. Incomplete captures are retried within a bounded deadline; semantic failures are logged and surfaced as typed error events, and the final files must still match delivered observations. The independent stream verifier reports producer failure reasons. Native verification must pass on the combined revision before any development success claim.
