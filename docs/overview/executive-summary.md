# ZARC Executive Summary

## Overview

ZARC (requirements revision 3.0.0) provides a vendor-neutral framework for automotive suppliers and OEMs to exchange engineering evidence—test results, verification records, and compliance artifacts—using existing tools and workflows.

## The Problem

Automotive engineering involves complex supply chains where:

- **Suppliers** must demonstrate compliance with OEM requirements
- **OEMs** need to assess supplier evidence and decide when independent or repeated verification is necessary
- **Evidence integrity** must be maintained across organizational boundaries
- **Configuration traceability** must link results to specific revisions
- **Acceptance authority** must remain with the evidence recipient

Traditional approaches rely on ad-hoc document exchange, manual verification, and implicit trust—creating risk, duplication, and delays.

## The ZARC Solution

ZARC defines standardized schemas, controlled baselines, and verification methodologies that enable:

| Capability | Benefit |
|------------|---------|
| **Controlled Requirements** | Single source of truth with traceability to architecture |
| **Evidence Schemas** | Standardized format for verification records |
| **Integrity Controls** | Cryptographic digests check byte integrity against a trusted reference; authenticity requires an independently trusted signature or provenance |
| **Scope Boundaries** | Clear separation of producer and recipient authority |
| **Portable Runtime** | Cross-platform verification without tool lock-in |
| **Verification Fixtures** | Candidate Renode, QEMU and SIL Kit fixtures; integration for development only — 0 of the 43 claims in `simulation/evidence-claims.json` carry an in-tree artifact binding and 2 carry an external CI run binding, so no retained execution evidence exists |

## Current Status

**ZARC 3.0.0 is a development baseline.** Key status indicators:

| Aspect | Status | Notes |
|--------|--------|-------|
| Requirements | **PENDING** approval | 382 requirements, 46 clauses |
| Architecture | **DRAFT** | 28 numbered chapters, 20 ADRs |
| Implementation | **CANDIDATE** | H0 prototype exists; see [integration status](../verification/integration-status.md) |
| Product acceptance | **NOT RUN** | Development results are not recipient acceptance |
| Conformance | **C0** | Candidate level |
| Virtual verification | **NOT RUN** | `0/12` VHL completion criteria established; Renode/QEMU/SIL Kit fixtures are Linux-only candidates with no retained execution evidence |

The requirements row above restates `docs/requirements/requirements.csv` and
`docs/requirements/clauses.csv`, and the register verifier is the authority for the approval
state. `PYTHONPATH=src python -B -m engineering requirements verify` prints, verbatim:

> Approval: PENDING; trust anchor: EMPTY (anchor at .github/allowed-signers/requirements admits no key for namespace zarc-requirements-approval); signature check: NOT RUN (no signature to check while the approval is pending); acceptance: NOT RUN.

and separately records that "Register and trace Evidence stay NOT RUN in both states, and no
document text, including an APPROVED record, promotes them".

The virtual-verification row restates
`python -B -m engineering.tooling.simulation.vhl_completion_dashboard --vhl-dir simulation/virtual-lab`,
which reports `"completion": "0/12"` and `Full-scope verdict: BLOCKED; acceptance NOT RUN.` at this
revision, and `simulation/evidence-claims.json`, whose `retention_summary` records
`in_tree_artifact_bindings: 0` and `external_ci_run_bindings: 2` over 43 claims. Its unresolved blocker
states that "the Linux lab campaign has not been demonstrated once with retained evidence".
`tests/test_overview_claims.py` re-derives each of these figures from the same records.

The architecture counts above are the inventory under `docs/architecture/`: 28 numbered chapter files
(the sequence skips 18 and 19) and 20 decision records under `adr/`. The deliverable register in the
[architecture README](../architecture/README.md) lists 30 rows `ARC-001`–`ARC-030` because `ARC-018` and
`ARC-019` name the `adr/` and `traceability/` directories instead of numbered chapter files; a register
row is not a chapter. `tests/test_architecture_verification.py` asserts the chapter and ADR counts stated
here against the tree.

This baseline is suitable for:
- Architecture review and feedback
- Integration planning
- Tool development
- Methodology evaluation

This baseline is **not** suitable for:
- Production deployment decisions
- Compliance certification
- Supplier approval

## For Decision Makers

### OEM Engineering Leaders

ZARC provides:
- Standardized evidence format reducing integration complexity
- Clear traceability from requirements to verification
- Tool-agnostic approach preserving existing investments
- Transparent status boundaries preventing over-claiming

### Supplier Engineering Leaders

ZARC provides:
- Clear requirements and acceptance criteria
- Standardized evidence submission format
- Portable verification reducing rework
- Explicit scope boundaries protecting IP

### Quality and Compliance Managers

ZARC provides:
- Controlled baselines with approval records
- Cryptographic integrity verification
- Complete traceability matrices
- Explicit "NOT RUN" boundaries preventing false claims

## Technical Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    ZARC 3.0.0 Baseline                       │
├─────────────────────────────────────────────────────────────┤
│  Requirements (382)  │  Architecture (28 chapters, 20 ADRs) │
├─────────────────────────────────────────────────────────────┤
│              Engineering Services (Python)                   │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │   Evidence   │  │  Composition │  │    Trust     │      │
│  │  Management  │  │   & Policy   │  │  & Security  │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
├─────────────────────────────────────────────────────────────┤
│              Verification Fixtures                           │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │    Renode    │  │     QEMU     │  │   SIL Kit    │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
├─────────────────────────────────────────────────────────────┤
│              Portable Runtime (C)                            │
│              Cross-platform verification                     │
└─────────────────────────────────────────────────────────────┘
```

## Adoption Path

### Phase 1: Evaluation (Current)
- Review requirements and architecture
- Run verification fixtures locally
- Provide feedback via GitHub Discussions
- Assess integration with existing tools

### Phase 2: Integration Planning
- Map ZARC requirements to internal processes
- Identify tool adaptation needs
- Plan pilot projects with willing partners
- Establish feedback channels

### Phase 3: Pilot Deployment
- Implement evidence generation for selected requirements
- Exchange pilot evidence with partners
- Validate end-to-end workflows
- Refine based on experience

### Phase 4: Production Use
- Full requirements coverage
- Multi-partner evidence exchange
- Continuous improvement integration
- Compliance documentation

## Key Differentiators

| Traditional Approach | ZARC Approach |
|---------------------|---------------|
| Ad-hoc document exchange | Standardized schemas |
| Implicit trust | Cryptographic integrity |
| Tool-specific formats | Portable runtime |
| Unclear acceptance authority | Explicit scope boundaries |
| Manual traceability | Automated trace matrices |
| Vendor lock-in | Open standards |

## Risk Mitigation

ZARC addresses common supply chain risks:

| Risk | ZARC Mitigation |
|------|-----------------|
| Evidence tampering | SHA-256 digest checks for covered artifacts against trusted references |
| Configuration drift | Exact revision tracking |
| Scope confusion | Explicit "NOT RUN" boundaries |
| Tool dependency | Portable C runtime |
| Vendor lock-in | Open standards; Apache-2.0 default license, MIT preserved for identified files (see [LICENSING.md](../../LICENSING.md)) |
| Acceptance over-claiming | Separate producer/recipient authority |

## Next Steps

1. **Review the requirements** at [Engineering Portal](https://zarc-labs.github.io/ZARC/)
2. **Read the architecture** in [docs/architecture/](../architecture/README.md)
3. **Run verification locally** using the [Verify the workspace](../../README.md#verify-the-workspace) guide
4. **Join the discussion** on [GitHub Discussions](https://github.com/zarc-labs/ZARC/discussions)
5. **Contact maintainers** for private consultations

## Contact

- **General inquiries**: [Repository issues](https://github.com/zarc-labs/ZARC/issues); do not disclose confidential material
- **Technical questions**: [GitHub Discussions](https://github.com/zarc-labs/ZARC/discussions)
- **Security concerns**: [Private Reporting](https://github.com/zarc-labs/ZARC/security/advisories/new)

---

*This document summarizes ZARC 3.0.0 as of December 2026. The requirements baseline is pending approval and the architecture is draft. Product acceptance has not been executed.*
