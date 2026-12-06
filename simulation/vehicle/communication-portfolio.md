# Communication portfolio — IDC-11

Implementation ledger for issue #408 WP06–17. Scope is virtual-only; no
product acceptance or physical conformance. The existing upstream and native
work in the repository is retained. Each row describes this candidate, not an
assertion that every existing artifact has been independently reverified.

| WP | Capability | Evidence and remaining boundary |
| --- | --- | --- |
| 06 | Classical CAN, CAN FD | Scoped functional queue tests; existing Renode CAN FD firmware and synchronized SIL Kit fixtures remain separate; new Linux SocketCAN ABI tests and optional dedicated vcan exchange; actual kernel peer and physical peer not run. |
| 07 | LIN | Scoped functional queue tests; existing lin.py and lin_cluster.py provide separate schedule/role reference. Independent physical peer and native integration remain open. |
| 08 | CAN XL | Open: selected profile, legal specification, upstream model and peer. |
| 09 | Automotive Ethernet | Abstract payload tests and actual loopback IP transports; no selected PHY or PLCA validation. |
| 10 | TSN, gPTP | Open: selected time profile, clock uncertainty, independent peer and timing evidence. |
| 11 | FlexRay, MOST | Open: lawful models, profile and peer. |
| 12 | J1939, ISOBUS, CANopen | Open: selected upstream bindings, schema and peers. |
| 13 | SOME/IP, SD | Open: pinned middleware, service IDs, discovery and independent peers. |
| 14 | DDS, ROS 2 | Open: pinned middleware, QoS and independent peers. |
| 15 | Zenoh, uProtocol | Open: pinned middleware and independent peers. |
| 16 | Internet and fleet transport | Actual HTTP/SSE, read-only HTTPS resource and local gRPC fixture tests; MQTT 3.1.1 optional Paho/Mosquitto adapter authored; actual broker exchange not run. QUIC, general REST API and production trust remain open. |
| 17 | Live telemetry and IPC | Actual SSE, WebSocket (including Node.js client), OS shared memory with a separate process; existing multi_telemetry.py provides a separate recorded/live native capture path. Separate recorded-capture HTTP viewer tested with generated capture-format records; actual native capture execution, live integration, browser verification and integrated regression remain open. |

Optional dependencies tested for this candidate: websockets 16.0, grpcio
1.80.0, protobuf 6.33.6. No required dependency or upstream license approval
change. Local model uses one logical clock only. The configuration, selected
profiles, requirements and independent evidence must be reconciled before
any conformance claim; requirements 5.0.0 are unchanged.
