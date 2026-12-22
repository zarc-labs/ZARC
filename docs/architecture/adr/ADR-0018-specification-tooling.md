# ADR-0018 - Public specification, catalog and SDK tooling from controlled sources

Status: Accepted (draft architecture).
Decision owners: Programme Owner, Tooling Owner.

## Context

ZARC-PRF-001/002/003 require a versioned profile catalog, a buildable Core profile and machine-readable conformance declarations. ZARC-STD-012 requires normative/non-normative separation; ZARC-STD-036/038 require independently governed implementations and a versioned conformance scheme. ZARC-DX-001/002 require a pinned SDK and reference ports.

## Decision

- The specification site, catalog and conformance declaration are generated from the active register and profile metadata; no parallel hand-maintained copy exists.
- Profiles declare required/optional requirements, dependencies, gates and evidence.
- The SDK pins toolchain, west/CMake workflows and offline caches; templates avoid core changes.
- Normative text, schemas and non-normative material are explicitly separated, with errata rules.
- Publication is reproducible from a checkout, without a hosted service.

## Consequences

- Documentation cannot drift from the register; the site build is a gate.
- Profile metadata becomes a maintained data set under change control.
- Generated output must remain readable and link-stable for external implementers.

## Alternatives considered

- Hand-maintained documentation: rejected because it drifts and cannot prove traceability.
- Documentation-only profile definitions: rejected because machine-readable conformance declarations are required.
- Hosted documentation platform: rejected for the H0/D offline path.

## Requirements addressed

ZARC-PRF-001, ZARC-PRF-002, ZARC-PRF-003, ZARC-STD-012, ZARC-STD-036, ZARC-DX-001, ZARC-DX-002.
