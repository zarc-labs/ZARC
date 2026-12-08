# ZARC-CON-014: enforce cross-clock transport freshness and uncertainty

Frozen requirement: ZARC-CON-014.

The selected transport freshness evaluator requires independent producer and receiver clock identities and boot epochs, a synchronization epoch, explicitly bounded offset correlation and relative drift, and a validity window. Conservative age interval includes uncertainty; missing synchronization, restart, future, stale and inconclusive cases fail closed. No clock discipline, source authentication or physical timing evidence is asserted. The evaluator is reusable by selected transport bindings; full provider integration is separate.

Verification: tests/simulation/test_transport_freshness.py. No physical device is required by these tests. Acceptance NOT RUN until configured verification and review are recorded.
