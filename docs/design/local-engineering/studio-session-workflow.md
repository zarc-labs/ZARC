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
This fixed fixture projection remains distinct from the scalar recorder described below.
Native continuous acquisition, integrated GUI and independent MDF verification remain open.


## WP10 persistent recordings

The Recordings tab captures a fresh functional workspace, the existing
validated UART source, or both. It records scalar samples from the selected
sources in pull order, with explicit source, provider, independent clock domain,
integer local timestamp, signal, unit and quality. Functional values remain
model observations, not firmware measurements. UART samples retain unverified
provenance; the original fixture report retains lifecycle markers. The recorder
does not invent a timestamp for lifecycle markers or synchronize source clocks.

The exclusive-create JSON Lines file has a revision-bound header, sequential
ordinals and a SHA-256 footer. The complete file is validated before any query
result is returned. A source error, channel/clock conflict, corruption or
capacity exhaustion cannot produce a successful seal. Bounds are 32 sources,
4096 channels, one million rows and 128 MiB per recording, whichever limit is
reached first; the operator can select lower row/byte bounds and use a new file
for the next acquisition. No automatic deletion or silent eviction. The seal
detects modification but does not authenticate the producer.

Search supports source, clock domain, signal, free text, local timestamp range
and pagination. Time ranges require a single source and domain. The desktop
can compare two distinct recordings and create new offline HTML plots with
independent per-channel axes; selected pages and truncation are shown. It
does not align recordings, interpolate values or assert synchronized time.

### Interchange assessment (ZARC-CON-033)

The selected candidate is ASAM MDF 4.10 scalar measurement export using the
optional pinned asammdf 8.8.35 library (LGPL-3.0-or-later; distribution and
dependency review still required). Sources:
https://www.asam.net/standards/detail/mdf/ ,
https://asammdf.readthedocs.io/en/stable/api.html ,
https://pypi.org/project/asammdf/8.8.35/ .
The exporter accepts at most 10,000 selected samples from one device-uptime
domain, maps milliseconds to seconds, writes independent groups without
resampling, and records the source seal, channel units, sample counts, value
types, file digest and unsupported semantics in a manifest. Logical ticks,
cross-domain alignment, lifecycle markers, source authentication and global
arrival order are not represented in MDF. No general MDF import, TDF or ODX
binding, independent consumer result or conformance claim is made. The core
recorder does not require the optional library.

Independent acceptance requires a separately selected and version-pinned MDF
consumer, with its licence and provenance reviewed. Compare the file digest,
channel names, sample counts, typed values, declared units and millisecond-to-
second timestamps with the original sealed recording. Retain the reader
version, input and report digests, loss inventory and reviewer disposition.
Do not treat a round trip through the writer library as independent evidence.

### Verification scope

Run `python -m unittest tests.local_exchange.test_studio_recording -v`.
Seven scoped tests passed in an isolated Python 3.13.5 environment using source
copies matched to repository Git blob hashes. A separate two-source synthetic
stress run retained 400,000 scalar samples (82,831,282 bytes), recorded in
5.152 s and queried in 7.031 s on the execution host. The last filtered page
and count were correct; peak process RSS was 98,704 KiB. These are development
measurements, not timing guarantees or native evidence. The 20,000-row
regression is reproducible in the test suite. For duration-based synthetic
acquisition use:

    python -m tests.local_exchange.studio_recording_soak build/wp10-soak.jsonl --revision COMMIT --seconds 3600 --rate 25 --sources 2

Use an existing output parent and a new filename; replace COMMIT with the
actual source revision. The script reports elapsed time, sample integrity,
lateness and traced Python allocation peak. A native continuous producer,
duration-based native soak, full GUI journey, exact-main CI and independent
MDF reader remain open; the optional writer was not installed on the test host.


## Native P01 application-grant recording and MDF peer check

The Native recordings tab follows the existing P01 grant trace and native
Renode/QEMU UART captures through the existing cross-checking adapter.
Select the capture directory, HPC UART file, exact expected grant count
(1–1024), recorded or follow mode, idle timeout, and maximum acquisition
duration. The producer's grant clock is APPLICATION_LOGICAL_MS, not a shared
emulator clock or device uptime. The adapter emits 11 scalar observations
per validated grant: front and rear ADC count, demand, output and sequence,
and HPC front sequence, rear sequence and output mask. Body and power have
no per-grant sample in this profile. Model inputs are not represented as native
measurements. Already observed grants must not change; the final snapshot is
revalidated before the recording is sealed. Timeout, conflicting observations,
incomplete or excess grants fail closed. A bounded capture window is not
evidence of unrestricted native streaming, physical timing, or acceptance.

Use the Recordings tab to query source p01 and domains
front.application-grant, rear.application-grant or hpc.application-grant.
P01 application time is not admitted by the device-uptime MDF profile.

For the UART MDF export, the Native recordings tab now invokes the optional
independent mdfreader 4.8.1 implementation. Its peer check verifies the
original recording seal, exact manifest, MDF digest/version, channel inventory,
units, integer values, sample counts and time-master timestamps. The result
does not establish source authentication, formal independent approval or
general MDF conformity. The two optional libraries are separately pinned:
asammdf 8.8.35 and mdfreader 4.8.1. See
https://pypi.org/project/mdfreader/4.8.1/ for the selected reader documentation
and review dependency licences before installation or redistribution.

On a provisioned Python host, run the focused integration and optional peer test:

    python -m unittest tests.local_exchange.test_studio_native_recording -v

To check an existing local export:

    python -m engineering.local_exchange.studio_mdf_peer RECORDING EXPORT_FOLDER

The new native adapter and peer verifier were compiled locally from copies
matching their Git blob hashes. Seven isolated boundary checks passed with a
mock capture snapshot, recording validation helper and reader data vectors;
this is not execution of the repository integration suite. The optional writer
and reader were unavailable on the execution host, so the real interchange
test remains NOT RUN. The native producer and desktop journey also remain
NOT RUN. The existing duration-based synthetic soak remains separate from a
native duration campaign.


### Provisioned verification campaign

The workflow `.github/workflows/verify-studio-recordings.yml` runs when the
recording implementation or its verification files change on main, and can
also be dispatched explicitly. It provisions the two optional MDF peer
versions and retains the resolved dependency installation report and package
inventory. The MDF job rejects skipped tests. The desktop job runs an actual
Tk window with a virtual display, using a functional workspace and explicitly
synthetic P01 fixture text; this does not execute native firmware. The separate
one-hour synthetic acquisition job requests 25 scalar samples per second from
each of two sources (180,000 total), retains the recording and reports integrity,
elapsed time and traced allocation peak. Its result is not a native soak or
physical performance guarantee. A workflow definition or merge is not a
passing execution result; inspect artifacts and results for the exact revision.


### Sustained native acquisition profile

The separate `zarc.p01-sustained-demand/1` demand schedule admits 1–3,600
one-second application grants in one native P01 campaign. The original
`zarc.p01-demand/1` retains its 32-grant limit. A full profile requests one
hour of application logical time, not one hour of wall-clock or synchronized
emulator time. The extended trace limit is 4 MiB; native UART files retain
the existing 16 MiB limit each. The recorder still fails closed at its
configured row and byte bounds. The native campaign can be given an explicit
wall-clock timeout up to 14,400 seconds only for the sustained profile.

The recorder projects 19 scalar observations per grant when all five native
roles are cross-checked, including body and power matched CAN endpoint
demand, epoch and sequence information. Older captures without endpoint
records retain their 11-scalar profile; missing observations are not
fabricated. In follow mode, an as-yet-unpublished required native record can
be awaited within the idle/duration bounds. Contradictory records, changes
to an already validated grant, cancellation or incomplete capture fail the
recording. Logical time remains distinct from device uptime.

The sustained native verification command is
`python -m engineering.simulation.studio_native_soak --source CHECKOUT --commit COMMIT --output NEW_DIRECTORY --grants 3600 --timeout 10800`.
It requires the existing provisioned, isolated Linux P01 native environment
and revision-pinned firmware images. The command starts the existing native
campaign, records actual observed grants as they arrive, requires the native
campaign oracles and cleanup to pass, then compares the live recording digest
and row count with a deterministic recording from the final verified native
projection. The report retains the application duration, host elapsed time,
sample rate, recording and campaign digests, and scoped result. This is not a
general physical vehicle or unrestricted native stream capability.

The existing Renode workflow verifies the recorded five-node native evidence
on its normal run and exposes the optional manual input
`studio_native_soak_grants` (0 disables it, 1–3,600 selects the sustained
campaign). The host-only regression
`python -m unittest tests.local_exchange.test_studio_native_soak -v`
constructs explicit synthetic native-format records for all 3,600 grants,
checks all five roles and 68,400 scalar observations, and checks replay and
failure boundaries. Neither a test definition nor a merge establishes a
passing execution result. The actual sustained emulator run, MDF peer
interoperability, graphical desktop journey and exact-revision integrated
verification require observed passing evidence; acceptance remains NOT RUN.


### Project-bound native recording
The native acquisition entry point also accepts `--project PROJECT.json`
instead of `--grants`. It reuses the upstream exact-revision P01 project
validator and requires explicit short or sustained demands. Short projects
require a timeout no greater than 3600 seconds. A retained canonical
scenario and, where selected, project fingerprint must match the completed
native runner and its retained canonical inputs before a recording can be
sealed. The selected demand population determines the expected grant count.
The generated 3600-grant default remains unchanged. This allows a Studio
authored native P01 export to drive the existing recording workflow without
an independent topology or scenario substitution. Full native execution and
acceptance remain unverified.


### Offline retained P01 campaign reconciliation
The separate read-only verifier can re-derive the selected native projection
from retained artifacts without starting any simulator:

    PYTHONPATH=src:. python -m engineering.simulation.p01_retained --campaign RUN_DIRECTORY --source CHECKOUT --commit COMMIT --sha256 CAMPAIGN_SHA256

The campaign directory is the directory containing the canonical
`campaign.json` and the existing `native/` artifact tree (for the sustained
recorder use its `run/` subdirectory). Obtain the expected SHA-256 and exact
source commit independently of the files under review. The selected clean
checkout supplies the existing project/scenario admission and must match
the recorded source commit. The verifier checks the report identity,
terminal state, project/scenario digests and binding, fixed capture and
Robot XML inventory, and grant count. It invokes the existing
`verify_output` projection and compares its full canonical result with the
retained report, checking the artifact identities again afterwards.
It reads only the known retained paths, rejects linked components and
requires a trusted quiescent evidence directory. This is scoped historical
artifact reconciliation, not a new native execution, a re-run of the
original independent guest/plant oracles, tool/image revalidation, producer
authentication or physical acceptance. The historical Studio replay can
use the same independently retained campaign digest. The new host tests
exercise pin, input and projection boundaries with explicit fixture
dependencies; full native verification remains separate.
