# ZARC Governance

This document describes the decision-making process and maintainer roles for the ZARC project.

## Project Roles

### Maintainers

Maintainers have write access to the repository and responsibility for:

- Reviewing and merging pull requests
- Ensuring CI/CD pipeline health
- Enforcing code quality and terminology standards
- Managing releases and baselines
- Coordinating with external stakeholders

Current maintainers are listed in [AUTHORS.md](AUTHORS.md).

### Contributors

Anyone who submits a pull request or participates in discussions. Contributors are expected to follow the [Code of Conduct](CODE_OF_CONDUCT.md) and [Contributing Guide](CONTRIBUTING.md).

### Reviewers

Domain experts who provide technical review on specific areas:

- **Requirements**: Requirements baseline changes
- **Architecture**: System design and allocation decisions
- **Implementation**: Source code and test quality
- **Verification**: Evidence and validation methodology

## Decision Process

### Requirements Changes

Requirements changes follow the controlled process in the [requirements register](docs/requirements/5.0.0/README.md):

1. Propose changes via issue or discussion
2. Impact analysis across affected requirements and clauses
3. Owner decision recorded with rationale
4. Approved amendment published as new immutable baseline
5. Previous baseline remains as historical record

### Architecture Changes

Architecture decisions follow the ADR process:

1. Draft ADR proposing the decision
2. Review period for stakeholder feedback
3. Decision recorded with status (proposed/accepted/deprecated/superseded)
4. Implementation trace linked to requirements

### Code Changes

Code changes follow standard pull request workflow:

1. Branch from current main
2. Implement change with tests
3. Run workspace checks (see README)
4. Submit pull request with clear description
5. Review by at least one maintainer
6. CI must pass for a verified baseline; development merges without completed CI remain unverified and require explicit maintainer direction.

## API and interface decision authority

A proposed public contract change identifies the affected requirement and clause IDs, schema and interface identities, supported configurations, compatibility consequences, migration and rollback paths, and evidence needed from each affected role. The accountable architecture or contract owner records the decision in the applicable ADR or controlled change request; a software maintainer may not unilaterally change a normative obligation. Unassigned authority or unresolved impact blocks the applicable approval. Record dissent and conflicts alongside the decision.

## Independence and conflicts of interest

Authors and reviewers declare their organization, contribution, relevant interests and conflicts for the exact revision and scope. A person who authored the affected work, has an unresolved conflict, or cannot establish competence may provide technical input but cannot act as the required independent approver. Record recusal, alternate reviewer, scope and rationale. Until a qualified alternate accepts the role, the corresponding gate remains open. AI-assisted review is not an independent approval.

## Ownership, succession and recovery

The listed maintainer is presently the documented single-maintainer dependency. No second organization or alternate custodian is assumed, and no recovery transfer has been exercised: the dependency is recorded as open, not mitigated. The proposed mitigation is to appoint an authorized independent custodian and exercise a recovery transfer before claiming succession readiness (ZARC-ADOPT-039 and independently scoped ZARC-ADOPT-039.1).

The recovery record must identify the authorized primary and alternate custodians, repository and immutable release identities, publication index, controlled requirements registry and manifests, errata and change history, test sources and retained evidence, infrastructure and toolchain configuration, access-transfer procedure and support responsibilities. Credentials and private signing keys are never committed to public records; recovery and rotation follow the owner's approved private process.

Exercise restoration in an isolated authorized environment with a second organization: compare restored release and registry digests, reconstruct the publication index and errata, reproduce a selected test asset, record missing access or unavailable evidence, and retain the independent custodian's signed decision. Do not mark the exercise complete from a backup listing or a maintainer-only test. Until a participant and actual restoration result are recorded, succession and independent custody remain open.

## Release Process

### Requirements Baseline

Approved requirements baselines are versioned (e.g., 5.0.0). The active terminology revision remains pending formal signing and freeze. Each published, approved baseline:

- Has a unique tag in the repository
- Includes approval decision record
- Records artifact SHA-256 hashes
- Remains immutable after publication

Before publishing an approved requirements revision, the accountable signer must verify the controlled manifest and publication digests, record the authorized decision and exact scope, and sign the canonical decision bytes using the process in the requirements register. The separately trusted signer configuration must establish authority for that revision. Run the approval-required verifier and required exact-commit CI before publishing a new immutable tag. Record the new commit and tag; never move a historical tag.

The maintainer's recorded direction to proceed with engineering work is not the formal requirements signature, independent architecture verdict, or product acceptance. A missing signature or failed approval-required check blocks publication of an approved requirements revision. Do not generate or commit a private key, invent a signature, or reuse an earlier signature for changed decision bytes.

### Software Releases

The Python software package follows semantic versioning:

- **Major**: Breaking API changes
- **Minor**: New functionality, backward compatible
- **Patch**: Bug fixes, backward compatible

Release process:

1. Update version in `pyproject.toml`
2. Create release branch
3. Run full verification suite
4. Tag release commit
5. Publish release notes

### Release asset checksums

Forward convention: every newly published release attaches its checksum file
named `SHA256SUMS.txt`, one `<sha256>  <filename>` line per attached
artifact.

Historical names are preserved: earlier ZARC release tags attached the
checksum file as `SHA256SUMS` (no extension) — observed for
`requirements-v1.0.0`, `requirements-v1.1.0` and `architecture-v1.0.0`
(release asset listing checked 2026-12-17). The `requirements-v5.0.0`
release already uses `SHA256SUMS.txt`. Published tags and their assets are
immutable, so historical checksum files are never renamed or re-published;
the naming convention applies only to artifacts published after this record.

## External Engagement

### Vendor and Supplier Interaction

External organizations may:

- Review public requirements and architecture
- Submit questions via GitHub Discussions
- Propose extensions via the change process
- Request private consultations via maintainers

### Confidential Information

Do not share proprietary information in public issues or pull requests. Contact maintainers directly for private discussions.

## Conflict Resolution

Disputes are resolved through:

1. Direct discussion between parties
2. Mediation by maintainers
3. Final decision by project lead if needed

All parties are expected to engage respectfully per the [Code of Conduct](CODE_OF_CONDUCT.md).

## Changes to This Document

Changes to governance require:

1. Pull request proposing the change
2. Review period appropriate to the change
3. Recorded maintainer approval
4. Documentation of rationale in commit message
