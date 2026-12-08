# Bind DDS, Zenoh and QUIC service requests to provider incarnation

Trace: ZARC-CON-012, ZARC-CON-018, ZARC-INT-001.

Reuses the merged IncarnationEndpoint and IncarnationClient. Each provider has a fresh process identity separate from its logical epoch; non-handshake requests require that identity before reaching the registry. A restarted provider cannot accept a stale session even at epoch one. Refusals identify the responding provider; ambiguous outcomes invalidate the client without automatic replay. Existing wire fixture identity is not authentication or a durable replay cache. Regression tests exercise actual isolated endpoint processes where the pinned dependencies exist. External conformance, approved wire contract and production acceptance remain NOT RUN.
