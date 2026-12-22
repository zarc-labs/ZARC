# ADR-0006 - Manifest-driven composition with fail-closed validation

Status: Accepted (draft architecture).
Decision owners: Platform Owner.

## Context

ZARC-PL-001 requires an immutable composition manifest per target; 003 rejects unsupported modes and conflicting resources; 004 describes wiring with native board/device configuration; 005 separates product policy from board wiring; 009 rejects Kconfig/devicetree/product conflicts; 024 reconciles intended, configured, built, deployed and observed identities. ZARC-ENG-032 requires the reason for each rejected component placement.

## Decision

- A single versioned manifest declares target, components, contracts, bindings, budgets, providers, product policy and evidence references. It is resolved by CMP-007 at build and boot.
- CMP-008 validates the selection against profile rules, dependencies, resource ownership and declared limits; validation is fail-closed and produces a machine-readable report (INT-006) with a reason for each rejection.
- Wiring remains native (devicetree/Kconfig) but is referenced, not duplicated; product policy is a separate layer.
- Identity reconciliation (intended/configured/built/deployed/observed) is emitted to evidence.

## Consequences

- Configuration errors are caught before deployment and leave a report.
- The manifest becomes a controlled artefact with schema versioning and its own review.
- Highly dynamic runtime reconfiguration is not supported in the core; profile components must request it explicitly.

## Alternatives considered

- Free-form build variables: rejected because identity and evidence cannot be reconstructed.
- One manifest per build tool: rejected because the engineering record would fork.
- Runtime discovery: rejected for determinism and safety evidence.

## Requirements addressed

ZARC-PL-001, ZARC-PL-003, ZARC-PL-005, ZARC-PL-009, ZARC-PL-024, ZARC-ENG-032, ZARC-VER-023.
