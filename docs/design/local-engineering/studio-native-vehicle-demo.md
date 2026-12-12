# Selected five-node native vehicle demonstration

The Native vehicle demo tab owns a single fresh P01 run. It uses the existing
four-ECU Renode plus ARM64 Linux QEMU campaign, first checking native network
exchange and then native thermal feedback in a separate guest boot. Use a
trusted, already provisioned disposable Linux runner with an isolated active
loopback-only network namespace, noninteractive permissions for the existing
native runner, and P01 firmware and HPC image manifests built from the exact
checkout. This is not a Windows-native installer or a physical vehicle.

Select a new output directory outside the checkout, then start the native
demonstration. Open the read-only 3D viewer in the same runner environment
while the campaign is active. The viewer follows complete observed grants,
declares the two CAN FD segments and Ethernet membership, and retains the
completed projection. Declared network membership is not packet capture.
Cancel requests terminate the owned native process group and verify that the
namespace returns to its admitted loopback-only state. Failed or cancelled
runs are not presented as passing evidence. Start a fresh run in another
output directory to compare its selected logical observations.

For headless execution in the same admitted environment:

```sh
PYTHONPATH=src:. python -m engineering.simulation.p01_demo \
  --source "$PWD" --commit "$(git rev-parse HEAD)" \
  --output /tmp/zarc-p01-first --second-output /tmp/zarc-p01-second
```

The runner retains `runner.log`, the native Robot outputs and UART captures,
`campaign.json`, and the repeat `comparison.json` if both runs complete.
The selected native input identities and observed results are recorded; a
logical replay match is not a shared emulator-clock or physical timing
measurement. The fixed network/thermal scenario, role-specific telemetry
coverage and prebuilt dependencies remain explicit limits. Arbitrary vehicle
stimuli, actual network frame acquisition, fully configurable topology, and
physical or independent acceptance remain open. No acceptance promotion.

Host contract tests: `python -m unittest tests.simulation.test_p01_demo tests.simulation.test_p01_vehicle_view -v`.
The Renode workflow schedules the same headless Studio service twice in a
disposable isolated namespace and retains both runs. Results are not
established by committing this workflow.

## Configurable native demand schedule

The optional scenario file is a bounded pre-run plan for the selected two-zone
plant. Each grant advances one application-time second and applies the two
virtual edge switches independently. For example:

```json
{"schema":"zarc.p01-demand/1","demands":[{"front":1,"rear":0},{"front":0,"rear":1}]}
```

Select the JSON file in the Native vehicle demo tab or pass
`--scenario /path/to/plan.json` to the headless service. One to 32 grants
are supported; the selected original seven-grant scenario remains the default.
The native runner checks the actual GPIO/PWM and ADC observations against
the thermal model and independently recorded HPC grant. The admitted plan
is copied and digest-bound to the execution report; repeat comparisons require
the same plan. This is not arbitrary live stimulus control, a configurable
native topology, or physical validation. Runtime execution must still be verified.

## Revision-bound native vehicle projects

Save a native vehicle project in the demo tab after naming the legacy project
and optionally selecting a demand plan. The new JSON stores the name, exact
checkout revision, all five native role/firmware allocations, the three
network memberships and optional scenario inline. Use the project file
instead of a separate scenario when launching; it is retained and digest-bound
to the run report. CLI: replace `--scenario` with `--project /path/to/project.json`.
Changing native topology or firmware references is refused because the selected
runner cannot execute arbitrary allocations. This is a selected P01 project
contract, not a general native architecture editor or migration of all legacy
functional/native project formats.

## Selected native CAN endpoint observations

The newly built body and power firmware records successful native CAN transmit
calls; front and rear record processed native CAN receive sequence identity
and demand. The observation adapter matches sender epoch/sequence and demand
to the exact receiving sample used by each plant grant. This exposes per-grant
edge-role data and two native CAN endpoint observations per completed grant
in the existing communication monitor. Legacy captures without these records
remain explicitly unsampled. New Studio-managed runs require the complete
matched inventory. This is native application/driver endpoint evidence, not
raw bus-frame capture, physical wire timing or arbitrary network inspection.

## Native diagnostic and lifecycle view

The P01 observation source retains bounded native UART boot, lifecycle, fault,
log, HPC zone state and failure records per role. The shared viewer displays
and exports the role-local diagnostic projection, including failed runs whose
plant frames are rejected. Device ticks are not merged across unrelated
clocks. Empty or unavailable logs do not establish ECU health. This is
read-only observed diagnostic metadata, not a remote diagnostic service,
journal persistence, fault injection or a qualified diagnostic protocol.

## Project isolation and run-bound recordings

Switching or creating a legacy project closes the previous native provider
owners and local viewer, clears old session/evidence selections and resets
functional editor state. New background operations clear the prior export
selection; invalid capture projection does not prevent completion processing
or produce a passing displayed result. In the native demo tab, record the
completed run's immutable observed scalar projection directly into the
existing recording system. The recording source includes the run identity,
and all observed roles are available for queries and charts. Legacy captures
without edge observations omit those signals. This is bounded selected
application-grant acquisition, not continuous arbitrary native packet or
device-clock acquisition.
