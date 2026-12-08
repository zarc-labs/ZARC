# PL-010 — Exact configuration capability maturity

Candidate implementation for CMP-026 / INT-023 / ADR-0018.
Acceptance NOT RUN.

The reconciler consumes an externally pinned release plan and evidence inventory.
Each target is identified by silicon family, board/revision, profile, transport,
OS/version, toolchain/version, capability, exact source revision and SHA-256
identities of configuration, image, driver and application. No evidence is
inherited across target identities. The software, simulation, physical and
independent gates each retain the supplied verdict, evidence digest and origin.
Missing records become NOT RUN. Required nonpassing gates produce HOLD.
A reported passing gate requires a digest; unavailable or unexecuted records
cannot cite a verdict digest. Duplicate or unallocated records are refused.
The result is deterministic and digest bound.

Reported gate passes are not independently validated facts. This component
does not authenticate evidence, approve the required gate set, establish
performance envelopes, authorize a public support matrix or grant acceptance.
DX-002 publication remains dependent on approved evidence, exact release
scope, freshness and review. All physical and independent claims remain open.

Run from a complete checkout:

    PYTHONPATH=src:. python -m unittest tests.platform.test_capability_maturity -v

The six regression methods exercise missing/failed gates, reported passes
without publication authority, wrong board/build identities, distinct target
scope, unavailable evidence and duplicate/pin refusal.
