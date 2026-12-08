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

## Release Process

### Requirements Baseline

Approved requirements baselines are versioned (e.g., 5.0.0). The active terminology revision remains pending formal signing and freeze. Each published, approved baseline:

- Has a unique tag in the repository
- Includes approval decision record
- Records artifact SHA-256 hashes
- Remains immutable after publication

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
