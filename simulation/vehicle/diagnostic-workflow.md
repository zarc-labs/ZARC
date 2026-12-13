# VDC diagnostic interoperability candidate

Status: 27 isolated host unit tests PASS (9 new, 18 existing); no retained artifact of
that run is recorded in-tree, so the count narrates the authoring session rather than
evidencing a campaign. Native execution,
full repository CI, independent protocol peers and acceptance NOT RUN. The local
coverage fixture is an equivalent capability/role projection, not the exact full
repository matrix. No frozen requirement or acceptance status is changed.

This increment is restricted to in-memory byte arrays and existing digest-pinned
recorded fixture sessions. No CAN/Ethernet connection, vehicle address discovery,
routing activation, security access, command execution or calibration write exists.

| Work package | Local candidate scope | Still required |
| --- | --- | --- |
| WP25 | One private recorded body read identifier; unpadded classical CAN segmented data frames | Pinned UDS/ISO-TP profile, flow control, timeouts, native bus, independent peer |
| WP26 | Fixed in-memory diagnostic envelope and empty OBD supported-data bitmap | DoIP routing/lifecycle and OBD vehicle data profiles, independent peers |
| WP27 | Role-scoped local discovery and availability projection | Actual selected SOVD API and independent client |
| WP28 | Historical duty command and configuration measurement projection | XCP/CCP/A2L bindings and approved calibration authority |
| WP29 | Private XML/JSON service description and bounded local read sequences | Actual selected ODX/OTX formats and independent tooling |
| WP48 | Digest-bound workflow result for integration with local engineering tools | Interactive Studio and live twin integration |

The description is explicitly not ODX; sequence format is explicitly not OTX;
discovery is not an ASAM SOVD API. Byte examples are not claims of conformance.
The fixture identifier is private to this experiment; the body values are recorded
commands, not measured physical PWM. No engine/emissions data is fabricated.
Existing session authority is checked before every operation. Sequences validate
all steps before opening a session and release it on completion or refusal.

Run from the repository root:

    PYTHONPATH=src python -m unittest tests.simulation.test_diagnostic_workflow tests.simulation.test_diagnostic_session tests.simulation.test_diagnostic_events tests.simulation.test_diagnostic_console -v

Candidate links: ZARC-CON-019/020, ZARC-ADOPT-017/018, ZARC-STD-023,
ZARC-SVC-008/016, ZARC-CON-033. These are partial candidate links only.
