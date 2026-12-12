# Studio sessions and evidence workflows — candidate

The desktop now exposes the existing provider facade for logical functional ECU workspaces
and digest-pinned recorded native captures. Configure a session, start, step, stop/pause,
resume, reset or observe. Functional reset clears scheduled stimuli; configure again
from the workspace to rerun them. Recorded reset rewinds the verified capture.
The existing native lab remains a separate local batch execution; do not imply a
native provider implements step, pause or stimulus when it does not.

The capture monitor delegates to the existing multi-ECU UART stream. Its progress
rows are provisional and unverified, with separate device clocks. A final report is
sealed only when the stream completes its final validation. It does not authenticate
the source, execute firmware, establish synchronized time, or authorize reverse control.
The monitor never binds a network listener.

Existing local diagnostic authorization and digest pins govern exported interactive
dashboards. The verified twin scene path can export an interactive offline replay.
Scenario replay calls the existing functional/native-host C++ comparison and exports
its local HTML only after the comparison succeeds. The model is not native ECU telemetry.
Use new output files/folders; save project revisions under new filenames to preserve prior
records. No hosted execution, physical correlation, conformance or acceptance is claimed.

Regression selectors: tests/local_exchange/test_studio_sessions.py. Full desktop, real
native capture and integrated replay journeys must be checked on a provisioned host.

## Browser functional workspace

The browser edits the existing `zarc.studio-functional-workspace/1` schema and exports it for the desktop Functional ECU lab. It supports add/remove, explicit revision-bound local drafts, JSON import/export and interactive 3D ECU inspection. Browser integers are restricted to safe JavaScript integers; the local Python model supports a larger logical-tick range. The build validates the existing native fixture topology before exposing a read-only CAN FD view; no arbitrary native network editing or live browser execution is admitted. No WebGL is needed to inspect component details.

## Desktop architecture and local tools

Architecture is the initial desktop tab. The admitted four-ECU CAN FD topology is a schematic projection of the validated fixture, not a physical vehicle. The monitor renders actual provider stream rows as provisional, per-ECU observations and a separate device-uptime command chart; completed records are historical and incomplete captures are stale. The UI does not synchronize clocks or verify provenance. The native QEMU batch delegates to the existing admitted board provider after explicit local confirmation. The local tool report discovers executable paths only. Verified recorded scenes can be exported as GLB; arbitrary glTF/GLB imports are limited to read-only inventory inspection with no external resource resolution or geometry validation. No new native or hosted authority is introduced.


## WP10 capture projection — scoped candidate

The existing admitted UART fixture supports a read-only arrival-order timeline
including lifecycle markers and the three observations per ECU. The view retains
at most 21 records (12 signal observations, eight ready/done markers and one
gateway rejection marker); excess records fail the existing fixture validator.
No records are silently evicted. The desktop architecture chart selects PWM,
button, or both in separate lanes on a single ECU's local uptime axis. The
projection API filters by role, signal and inclusive local uptime range, and
compares two distinct completed recordings without aligning their clocks.
Lifecycle markers have no device timestamp; arrival order is not device time.
No source authentication, physical timing, reverse authority or acceptance is
asserted.

Regression selector: `python -m unittest tests.local_exchange.test_studio_capture_projection -v`.
This is not a continuous long-duration recorder. A multi-provider contract,
persistent retention/rotation, desktop search and recording comparison controls,
MDF interoperability evidence, sustained acquisition load and integrated GUI
verification remain open. Existing MDF candidates require separate profile and
independent-reader evidence before they can be claimed as Studio interchange.
