# WP07 — Interactive observation-only vehicle and digital twin

Implementation scope is software visualization for the supported isolated
reference host fixture, verified host recordings, virtual-lab retained
model/native UART traces, P01 native ECU/HPC grant observations, and verified
four-ECU native replay envelopes.
The common interactive Studio uses the vendored Three.js dependency and
the browser architecture editor camera and picking patterns. Original
standalone and offline viewers are retained for compatibility.

| Story | Implemented scope and evidence boundary |
|---|---|
| ST-069 | Shared interactive reference Studio renderer for the five source classes above. |
| ST-070 | Camera yaw/elevation/zoom, ray picking and keyboard-accessible selector. |
| ST-071 | Stable provider-specific component IDs and immutable observation bindings. |
| ST-072 | Two built-in profiles per provider plus configurable mapped JSON, glTF and GLB geometry. |
| ST-073 | Observed sensor validity, recorded button, model temperatures and raw selected observations. |
| ST-074 | Observed fixture lamps, drive/brake state, windows, model lights/fans and recorded duty command visualization. |
| ST-075 | Normalized host fixture displacement, modeled trace distance, wheel/grid motion and observed obstacle flag; no invented spatial obstacle location. |
| ST-076 | Explicit geometry, unit, provider, physical fidelity, clock and acceptance boundaries. |
| ST-077 | Component and ECU selection synchronized on the same captured frame. |
| ST-078 | Source selection binds only to that provider's observed fields and units. |
| ST-079 | Live/provisional host, digest-checked host replay, retained trace (liveness unverified), and verified native replay (integrity only). |
| ST-080 | Editable mapped JSON and static triangle glTF/GLB import, export and actual rendering; external resources and unbound components rejected. |
| ST-081 | Actual captured inventory drives frame selection and timestamp-based playback; native display time is illustrative, not shared device time. |
| ST-082 | Same-frame expected functional vs observed host comparison and native sequence command oracle; missing expected reference stays unavailable. |

## Run

From the repository root with its Python source directory on PYTHONPATH:

    python -m engineering.simulation.reference_studio --in-memory

Optional sources are enabled by:

- --recording HOST.json --recording-sha256 PIN
- --virtual-trace TRACE.jsonl
- --native-bundle DIRECTORY --native-sha256 PIN --native-variant revised --native-run first

Use the source selector in Studio. Geometry imports accept --geometry for
host, --trace-geometry for virtual lab, --p01-geometry for P01, and
--native-geometry for the native fixture. The selected model exports JSON, glTF or GLB through the same
read-only loopback server. A custom geometry must preserve component IDs and
bindings. A built-in ID may be replaced by an imported profile with that ID.
The mapped glTF profile is deliberately bounded, static and self-contained;
arbitrary scene hierarchies, animation, external textures, CAD and physical
validation are not part of this importer.

## Verification

Regression tests cover geometry, binding immutability, comparisons, actual
frame inventory, source routes, malformed evidence and optional Chromium
interaction. See tests/simulation/test_reference_live_scene.py and
simulation/virtual-lab/visualization/test_vehicle_live_view.py. Run with
the repository's existing PYTHONPATH convention and a provisioned compiler,
Chromium and Playwright for browser cases.

These implementation changes are not a declaration of requirement acceptance.
No physical dynamics validation, spatial environment model, hardware
feedback, source producer authentication, arbitrary third-party provider
integration or full acceptance is claimed. Native device times remain
separate. Missing expected reference, spatial data and physical observations
remain unavailable rather than synthesized. The original freeze is unchanged.

## P01 native five-node plant observations

Use the existing Reference Studio, not a second renderer. From a repository
checkout with the existing P01 native campaign running (or with its retained
capture directory and corresponding native HPC UART log):

```sh
PYTHONPATH=src:. python -m engineering.simulation.reference_studio \
  --p01-captures build/p01-plant-evidence/hpc \
  --p01-guest build/p01-hpc-evidence/plant-hpc-uart.log
```

Open the printed loopback address and select **P01 native ECU/HPC grant
observations**. The renderer follows complete application grants, exposes the
frame timeline and shows the five-node allocation. The front/rear ADC counts
and reported GPIO/PWM enables are cross-checked against the native UART
records, with each corresponding grant matched to the native HPC marker.
Model input voltage is explicitly a host model input. The body and power
roles have no per-grant sample in this thermal trace: the inspector does not
invent one. Capture-wide boot markers appear separately in the delivery
panel, not as historical frame values or current health. No arbitrary
topology, wheel movement, physical temperature or real bus frames are inferred.

Only complete newline-terminated records enter the view. Contradictory,
missing or malformed evidence invalidates the displayed frame inventory;
missing or incomplete initial records remain waiting. Files are bounded.
Polling is not proof of producer liveness, source authenticity, exact
heterogeneous clock synchronization or independent verification. Acceptance
remains NOT RUN and the browser has no command authority.

The host regression selector is `tests.simulation.test_p01_vehicle_view`;
its optional browser case requires Playwright and Chromium. The existing
P01 CI campaign additionally cross-checks the actual native captures and
retains `studio-native-3d.json` after the selected evidence gate succeeds.
This change does not launch the simulators or establish full P01 acceptance.

## Renderer recovery and profile consistency

All providers use the same keyboard-selectable SVG component-bound plan when WebGL is unavailable. The P01 provider now supports two built-in layouts and mapped geometry overrides. Playback uses actual frame intervals, stops on lost/invalidated inventory, and clears stale geometry links and sensor/actuator observations. The front wheel illustration uses the observed fixture steering angle, explicitly not a physical steering measurement. These are software-only changes, not physical acceptance.
