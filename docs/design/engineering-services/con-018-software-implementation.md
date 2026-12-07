# ZARC-CON-018: publish and validate selected host transport semantics

Frozen requirement: ZARC-CON-018.

Publishes machine-readable ordering, delivery, canonical message limits, backpressure and failure mapping for each of the nine existing host runtime adapter editions. Missing declaration, unsupported version, operations or size fail admission. Selected synchronous exchanges explicitly do not claim durable exactly-once behavior. No general physical transport, independent conformance or approved standard-edition claim.

Verification: tests/simulation/test_transport_contracts.py. No physical device is required by these tests. Acceptance NOT RUN until configured verification and review are recorded.
