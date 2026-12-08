# Route-bound functional reference graph

WP04/WP05/WP49 candidate. The existing graph master is executed after checking
an independently selected topology, catalog and campaign digest. Every selected
ECU has one graph component and every graph connection has one explicit directed
topology route with matching endpoints. Firmware artifact bytes for each used
profile are checked against the selected catalog. The complete finite stimulus
inventory is checked before resetting participants. The completed graph report
and route and firmware identities are bound into a deterministic evidence record.

Participants are caller-provisioned functional models, not the firmware whose
bytes are checked. Logical graph exchange has a one-step delay. No real protocol
conversion, transport, timing, native emulator invocation, deployment permission,
physical correlation, or independent acceptance is inferred. C0; acceptance NOT RUN.

Run: `PYTHONPATH=src:. python -m unittest tests.simulation.test_reference_graph_campaign -v`.
The three-ECU fixture tests deterministic execution, mismatched routes, altered
firmware, missing inputs/participants and failure propagation. Integration with
real provider execution, selected product profiles and full regression is open.
