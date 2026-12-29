# Virtual vehicle and partial networking

The Studio lab runs a deterministic behavioural model at 100 ms per tick.
It models gateway, powertrain, body and infotainment ECUs, routed UART, CAN,
Ethernet and SOME/IP signals, lifecycle events, transport faults and supplier
replacement. Every workspace shows the shared live signal and electrical
widgets. Open **Virtual vehicle lab** to control ignition, driving, parking,
selective wake, demand release, replacement, faults and log export.

## Network policies

| Policy | Behaviour |
| --- | --- |
| Functional domains | Independent power demand for powertrain, body and infotainment. |
| Shared zonal power groups | Body and infotainment share a wake and power group. A demand for either keeps both awake. |
| Always-on comparison | All ECUs remain active while ignition is on. |

These are illustrative policies, not replicas of an OEM implementation. A
synthetic CAN wake cluster (PNC) is accepted only when configured and CAN is
available. Unmatched and blocked requests are logged. After demand disappears,
the fixture suspends an ECU after 500 ms and gates its simulated supply after
another 2 s. Parking explicitly suspends unneeded ECUs immediately. A small
estimated wake receiver load remains after gating. The gateway stays active
while ignition is on, and driving demands cannot be released. A wake returns
the ECU to active on the next tick.

The lab integrates estimated watts over simulated time and compares them with
an always-on baseline using the selected suppliers' illustrative power values.
These are model assumptions, not measured energy savings. The bounded log
reports evictions and can be exported as JSON. Bus frames, received signals,
electrical values, power transitions, wake decisions, energy and replacements
are recorded with a sequence and simulated timestamp.

## Public architecture references

- [NXP CAN partial networking](https://www.nxp.com/products/interfaces/can-transceivers/can-partial-networking%3ACAN-PN)
  describes selective wake transceivers and low-power operation.
- [BMW Neue Klasse](https://www.press.bmwgroup.com/africa-dom-easteurope/article/detail/T0448372EN/four-superbrains-for-the-neue-klasse%3A-more-intelligent-more-efficient-more-powerful?language=en)
  describes four computing domains, zonal wiring and selective component power.
- [Volkswagen](https://www.volkswagen-newsroom.com/en/press-releases/id-aura-id-era-and-id-evo-volkswagen-unveils-three-concept-vehicles-in-shanghai-19202)
  describes a zonal electronic architecture for the ID. AURA concept.
- [Mercedes-Benz MB.OS](https://group.mercedes-benz.com/technology/digitalisation/operating-system/mb-os.html)
  describes infotainment, automated driving, body and comfort, and driving and
  charging domains.

Public descriptions inform the example choices. Cluster IDs, timings, vendor
profiles and electrical parameters are invented fixture values. No OEM
calibration, proprietary network database, safety qualification, physical
power switching or standards conformance is represented. The separately
verified Zephyr/Renode campaign exercises compiled ZARC code on two virtual
ECUs; it does not drive this four-ECU behavioural model.

## Architecture designer and ECU workbench

Open the architecture designer within the live lab. Select vehicle use cases,
additional devices and ECUs. Assign peripheral connections to controllers.
The designer adds a virtual CAN bridge when a device is moved away from its
default functional controller. Preview the generated controllers, required ports
and connections. Select a controller supplier and tune its gain and offset in
the ECU workbench. Test a candidate against a sensor input, then install the
validated architecture with ignition off. Start the lab and change installed
sensor inputs to observe peripheral and bus signals. Compatible suspended
controllers can be replaced in the live lab. Incompatible port combinations
are rejected.

The catalog contains bounded behavioural models for driving, lighting,
climate, media and supply monitoring. It generates a possible wiring plan
within that catalog. It does not establish real vehicle feasibility, electrical
compatibility, functional safety, production timing or supplier qualification.
The workbench uses declared synthetic controllers and bounded signal transforms.

Run the same composer and lifecycle model without Studio from the ZARC root.

~~~sh
node simulation/virtual-communication/vehicle-assembly-cli.mjs
node simulation/virtual-communication/vehicle-assembly-cli.mjs selection.json
~~~

The optional JSON file can contain `{"useCases":["lighting","climate"]}`.
The output includes the validated plan, final state and bounded event log.

The designer can also export the existing native runner's portable topology.
Supply the exact ZARC commit that will build the target. For a clean checkout:

~~~sh
node simulation/virtual-communication/vehicle-assembly-cli.mjs --topology "$(git rev-parse HEAD)" selection.json > /tmp/vehicle-topology.json
sha256sum /tmp/vehicle-topology.json
~~~

Pass the topology and its SHA-256 to `target_communication.py` with the
provisioned Zephyr workspace and a new output directory. The native runner
builds ZARC-linked Zephyr images and exchanges generic frames over Renode
Ethernet. The topology projection does not compile the behavioural peripheral
models, tuning, CAN/UART routes or supplier firmware. Export the assembly plan
separately to retain those design details. Linux host-process communication is
available through `topology_communication.py`. QEMU, Linux guest images and
physical flashing are outside this adapter's verified scope.
