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
