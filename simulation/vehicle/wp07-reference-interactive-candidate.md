# WP07 reference vehicle interactive candidate

This is an incremental candidate for WP07, not a closure of the work package.
The existing read-only loopback Reference Studio is extended, retaining the
SVG route as a fallback and reusing the vendored Three.js dependency. The
architecture editor's camera and ray-picking patterns informed the implementation;
the two viewers do not yet share a rendering module.

| Story | Candidate scope / remaining limitation |
|---|---|
| ST-069 | Interactive reference-host viewer; shared renderer across other providers remains open. |
| ST-070 | Camera yaw, elevation, zoom and component picking / selector. Browser execution required. |
| ST-071 | Stable component IDs and all 21 reference ECU roles, with illustrative geometry. |
| ST-072 | Two selectable illustrative geometry profiles; external configurable model format remains open. |
| ST-073 | Sensor validity and selected raw sensor output; physical sensor visualization remains open. |
| ST-074 | Headlamp, brake-lamp and selected fixture actuator state visualization; wider provider coverage remains open. |
| ST-075 | Not implemented: physical movement, environment integration. |
| ST-076 | Explicit logical units, illustrative geometry, no physical validation or spatial environment model. |
| ST-077 | Selected component/ECU and frame share the same captured observation. Browser execution required. |
| ST-078 | Bound to selected reference host observations only; arbitrary provider switching remains open. |
| ST-079 | Live/provisional, captured/unverified, completed matched-host distinctions; verified external recorded-mode loading remains open. |
| ST-080 | Not implemented in this slice: geometry import/interchange; existing reference glTF export retained. |
| ST-081 | Captured inventory drives frame selection and comparison; external replay work tracked separately. |
| ST-082 | Same-frame expected functional vs observed host inputs/outputs and whole-frame equality, provisional until final campaign match. |

Run the existing reference Studio with the repository source tree available
(the vendored dependency is served from the repository). If WebGL or the local
dependency is unavailable, the existing projection and ECU details remain
available. No command, actuator authority, network endpoint, or acceptance
status is added. Selection and visual configuration do not change the campaign.

Candidate tests are in tests/simulation/test_reference_live_scene.py; the
Playwright/Chromium case requires optional locally provisioned tools. Do not
claim a test pass or close a story without actual execution evidence.


Second slice: a bounded JSON box-geometry import/export profile preserves
observation bindings; optional --recording plus --recording-sha256 uses
checked_frames before a recording can enter the source selector. Live and
verified recorded sources retain separate snapshots. Playback uses actual
selected frame timestamps. Normalized fixture motion shifts the illustrative
grid and turns wheels, and the obstacle input is displayed without inventing
an obstacle position. Physical dynamics, actual CAD and arbitrary glTF/GLB
import are still outside this fixture's evidence scope.


Third slice: the same interactive Reference Studio now accepts
--virtual-trace PATH, reusing the virtual-lab snapshot and signal validators
for the actual retained grant inventory. The source selector distinguishes
host fixture, digest-pinned host recording, and model/retained UART trace.
Model windows, lights, drive/brake, temperature, fans, links and native role
status are mapped to illustrative components with explicit provider units.
The grid uses observed model distance; unavailable expected reference and
spatial environment data stay unavailable. Trace liveness is not established
by file polling, and retained native role records are never labeled live
hardware. The original standalone virtual-lab viewer is preserved.


Fourth slice: mapped static glTF 2.0 and binary GLB import/export now
interchange actual per-component indexed triangle meshes (including editable
custom meshes), stable IDs and local transforms. The same renderer displays
imported mesh triangles, not just an inventory. JSON remains supported.
Exported built-in IDs may be re-imported to replace that geometry profile;
--geometry configures host geometry and --trace-geometry configures virtual
lab geometry. The profile admits bounded self-contained static assets only,
rejecting external resources, unsupported transformations and unbound
components. This is not arbitrary CAD, animated scene or physical validation.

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
