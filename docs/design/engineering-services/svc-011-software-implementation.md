# ZARC-SVC-011: enforce service transition preconditions and deadlines

Frozen requirement: ZARC-SVC-011.

Each selected transition declares owner, source/target, exact required preconditions, bounded deadline and failure state. Admission does not fabricate completion. A trusted observed result commits the state; failed or deadline-expired attempts enter the allocated failure disposition and stale tickets cannot complete later attempts. This is a separate logical transition policy for a selected service; product-specific complete transition tables, actual executor integration and approved timing evidence remain separate.

Verification: tests/engineering_services/test_transition_contract.py. No physical device is required by these tests. Acceptance NOT RUN until the configured verification and review are recorded.
