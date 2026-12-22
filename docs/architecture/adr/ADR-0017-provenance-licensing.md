# ADR-0017 - Provenance, licence and supply-chain evidence register

Status: Accepted (draft architecture).
Decision owners: Quality Owner, Programme Owner.

## Context

ZARC-SUP-001/003/004/011/016/017/018 require supplier ownership, maintenance allocation, licensing boundaries, open-source core availability, exchange metadata and customer integration packages. ZARC-VER-003 requires build provenance and resolved dependencies; ZARC-R3-SU-02 requires supplier substitution under an unchanged contract; ZARC-ADOPT-034 requires dependency review before release.

## Decision

- CMP-029 maintains a provenance and licence register per component and release, aligned with SBOM content: component, version, digest, source, licence, obligations and support status.
- Release evidence binds the register to the exact artefacts and configuration; missing provenance blocks the release evidence pack.
- Supplier admission allocates maintenance and change-impact responsibility; customer-specific integration packages are separate from the common core.
- The common core is published under the declared open-source licence with reproducible build inputs and no mandatory proprietary service.

## Consequences

- Licence and provenance review becomes part of the release gate, with a machine-readable artefact.
- Supply-chain substitutions remain possible only through the contract boundary and are evidenced.
- The register duplicates some SBOM content by design so the evidence package is self-contained.

## Alternatives considered

- Relying on the build system's SBOM only: rejected because scope and obligations vary by release and supplier.
- Per-supplier private registers: rejected because the recipient could not verify the whole package.
- Deferring provenance to certification: rejected by ZARC-VER-003.

## Requirements addressed

ZARC-SUP-001, ZARC-SUP-003, ZARC-SUP-011, ZARC-SUP-018, ZARC-VER-003, ZARC-R3-SU-02, ZARC-ADOPT-034.
