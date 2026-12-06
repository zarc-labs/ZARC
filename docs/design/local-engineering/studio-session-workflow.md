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
