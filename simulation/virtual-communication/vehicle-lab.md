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
