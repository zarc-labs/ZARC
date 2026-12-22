# ADR-0009 - Simulation as a first-class but distinct evidence environment

Status: Accepted (draft architecture).
Decision owners: Verification Owner.

## Context

ZARC-VER-005 requires stated simulation limits and physical correlation for simulation claims. ZARC-VER-014 requires FMI or equivalent co-simulation interfaces. ZARC-ENG-010..014 require declared virtual-provider fidelity, provider replacement, virtual-to-physical tolerances and time advancement. ZARC-ADOPT-035/047/052 require reproducible SDK, virtual ECU and SIL/HIL orchestration. ZARC-OUT-007 requires equivalent logical scenarios on virtual and physical environments with model limits exposed.

## Decision

- The Virtual Platform Backend (CMP-020) executes the same logical test scenarios as physical targets through the fixture API (INT-010/INT-016).
- Every simulation claim records provider, model version, fidelity, timing semantics, device coverage and limitations; virtual evidence is tagged as simulated and never substituted for physical evidence.
- Virtual-to-physical comparison tolerances are predeclared per correlated behaviour (ZARC-ENG-012).
- Co-simulation uses a standard-compatible test-bench interface (FMI where selected); time advancement responsibility is explicit (ZARC-ENG-013).
- The conformance kit (CMP-027) can run on host, SIL or HIL with the same test definitions.

## Consequences

- Early evidence is available before hardware, with honest fidelity labels.
- Maintaining scenario portability requires a logical test format and provider adapters.
- Correlation claims need physical measurements, which are gate-controlled and currently NOT RUN.

## Alternatives considered

- Simulation-only verification: rejected by physical evidence requirements.
- Separate simulation test suites: rejected because equivalence claims would be unverifiable.
- Vendor-locked virtual ECU: rejected by provider-replacement requirements (ZARC-ENG-011).

## Requirements addressed

ZARC-VER-005, ZARC-VER-014, ZARC-ENG-010, ZARC-ENG-011, ZARC-ENG-012, ZARC-ENG-013, ZARC-ENG-014, ZARC-ADOPT-047, ZARC-ADOPT-052, ZARC-OUT-007.
