# ADR-0020 - Profile variability by configuration, not forks

Status: Accepted (draft architecture).
Decision owners: Platform Owner, Programme Owner.

## Context

The register defines scopes H0, H1, D, LAB, P, PORT, R and many optional profiles (HPC, zonal, safety, security, AI, virtual, interop, update, tooling, industrial, and sub-profiles). ZARC-PRF-001 requires a versioned catalog of required/optional requirements per profile. ZARC-ADOPT-022/045/053 require zonal coexistence, reference kits and per-profile budgets. ZARC-PL-001/003 require manifest-based composition and rejection of unsupported selections.

## Decision

- One architecture, many configurations: profiles select components, bindings, budgets and evidence; they do not create source forks.
- The manifest is the single record of a selected configuration; profile rules are machine-readable and validated.
- Optional components are built as adapters/services behind the same contracts and are absent from the core image when not selected.
- Each profile declares its measurable budgets and gate evidence; unsupported combinations fail admission.
- The reference platform kit (CMP-030) covers MCU, heterogeneous SoC and zonal/industrial variants through configuration and board support, not separate architectures.

## Consequences

- Maintenance and evidence scale with profiles, not with forks.
- Some profile combinations will be infeasible; the validator must state why rather than degrade silently.
- Profile metadata and budget baselines require ongoing ownership.

## Alternatives considered

- Separate product branches per profile: rejected because contracts and evidence would diverge.
- Build-time conditional code without a manifest: rejected because configuration identity would be unrecoverable.
- Single maximal image with runtime feature flags: rejected for footprint, attack surface and timing determinism.

## Requirements addressed

ZARC-PRF-001, ZARC-PL-001, ZARC-PL-003, ZARC-ADOPT-022, ZARC-ADOPT-045, ZARC-ADOPT-053, ZARC-SYS-010, ZARC-TEC-002.
