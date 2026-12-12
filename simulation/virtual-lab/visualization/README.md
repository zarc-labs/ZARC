# Virtual lab visualization

Visualization and reporting of virtual vehicle execution and evidence.

## Purpose

This directory contains tools and interfaces for visualizing virtual vehicle state, execution progress, scenario results and verification evidence.

## Visualization targets

- **Vehicle topology**: ECU connections, network topology, signal flow
- **Execution state**: ECU boot status, task execution, resource utilization
- **Scenario progress**: Active scenarios, step completion, pass/fail status
- **Evidence presentation**: Traceability matrices, gap analysis, verification reports
- **Comparison views**: Virtual vs physical hardware evidence side-by-side

## Current status

Two read-only loopback views consume the same campaign trace and never write it:

```
python -m vehicle_studio --trace <out>/vehicle.jsonl --port 8767
```

- `/` is the retained-observation table view (`vehicle-studio.html`): native ECU
  roles, reference model plant, network availability.
- `/live` is the live 3D view (`vehicle-live-3d.html`): an illustrative three.js
  vehicle that reacts to the newest complete grant, beside the raw signal table
  and an event log. Wheels turn with modeled speed, window glass follows the
  modeled window position, lamps follow modeled light duty and brake position,
  the battery column follows state of charge, and a lost supply dims the scene.

`/api/state` serves the retained snapshot; `/api/live` serves the same snapshot
flattened and range-checked by `vehicle_live_view.py`, together with the events
observed since the previous grant. three.js is served from the single vendored
copy at `website/vendor/three.min.js`; the page makes no other network request.

## Limitations

The 3D view is an illustration of live model state. It is not vehicle CAD, it
adds no dynamics of its own, and it cannot promote anything: every record
carries `MODEL_ONLY` and `NOT RUN` forward from the campaign. Geometry, lamp
brightness and wheel motion are display choices, not measurements. The view is
for human review and is not verification evidence.

## Design goals

- Interactive visualization of complete vehicle state
- Real-time execution monitoring
- Post-execution evidence review and analysis
- Export capabilities for reports and audit evidence
- Integration with existing ZARC requirements portal

## Further limitations

- Real-time visualization may affect execution timing in a co-scheduled host
- Complex vehicle topologies may require specialized visualization tools

## Retired standalone tooling

The standalone synthetic telemetry bridge has been retired from the active tree. Current revision-bound P01 and vehicle observation adapters remain available; the retired bridge was not required by active CI or its tests.

The P01 UART browser viewer is transferred to [ZARC-Studio](https://github.com/zarc-labs/ZARC-Studio/pull/140); product snapshot parsing and CLI export remain in `../verification/p01_observations.py`. The other reference vehicle view remains here while its `TraceProvider` and Docker consumers are reconciled.
