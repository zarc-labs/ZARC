# Selectable host service adapter runtime

Requirements: ZARC-CON-010, ZARC-CON-012, ZARC-CON-016, ZARC-CON-018, ZARC-INT-001; architecture ADR-0007.

The runtime connects existing host providers to BindingRegistry admission. Exact selected implementation identity, role, operation subset, logical payload budget and local fixture options are checked before construction. The host owner explicitly opens or closes the adapter; a local generation token prevents old calls after close. Failed/ambiguous exchanges invalidate the session, with no automatic fallback or retry. Application refusal conservatively requires reopening. Reset invalidates the session even when the response is successful.

Available implementation selections: private Unix stream, gRPC, MQTT 3.1.1, DDS, ROS 2, Zenoh, QUIC, HTTP fixture and WebSocket. Selection does not create remote authority; callers must allocate and admit the underlying local provider separately. DDS/ROS/Zenoh optional SDK availability remains external. Existing providers do not all establish a unique peer-process incarnation; provider-specific physical restart identity, transport timing, wire overhead, native controller integration and external interoperability remain open. No safety or security conformance claim.

Logical JSON budget excludes binding-specific framing/overhead. The test exercises a real private Unix-socket peer and verifies operation, payload, epoch and generation boundaries. No new dependency or frozen requirement change.

Run: PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p test_protocol_runtime.py -v
