# Getting Support

This document describes how to get help with ZARC.

## Documentation

Start with the [README](README.md) and [Engineering Portal](https://zarc-labs.github.io/ZARC/) for:

- Project overview and scope
- Requirements browser
- Architecture documentation
- Getting started guides

The checkout is authoritative; the portal is a published copy of one recorded revision. Measured
2026-12-24: the published site declares requirements `requirements-v5.0.0-terminology-draft.1` and
architecture `5.0.0-draft.1` from source revision
[`f1ce9711`](https://github.com/zarc-labs/ZARC/commit/f1ce97117f89cc1e6fb2eee16fb7063dde36ca5a), which
is 292 commits behind the default branch. That branch records
`requirements-v3.0.0-terminology-draft.1` as the active revision
([`docs/architecture/README.md`](docs/architecture/README.md)) and lists `requirements-v5.0.0` as the
previous tag ([`docs/architecture/baseline.json`](docs/architecture/baseline.json)). The site is
rebuilt only when [`.github/workflows/publish-engineering-portal.yml`](.github/workflows/publish-engineering-portal.yml)
is dispatched against an exact revision, so portal revision labels are dated by construction: when the
portal and the checkout disagree, follow the checkout and treat the portal as the older publication.

## Questions and Discussions

For general questions, usage help, or design discussions:

- **GitHub Discussions**: enabled for this repository (verified 2026-12-24: the repository API reports
  `has_discussions: true`, and `GET https://github.com/zarc-labs/ZARC/discussions` returns HTTP 200).
  Use [GitHub Discussions](https://github.com/zarc-labs/ZARC/discussions) for questions, usage help,
  design discussions and feature requests

## Bug Reports

For confirmed bugs in the software or documentation:

1. Check existing [issues](https://github.com/zarc-labs/ZARC/issues) first (the GitHub issue tracker is
   enabled for this repository, verified 2026-12-24 through the repository API `has_issues: true`; the wiki
   is not)
2. Create a new issue with:
   - Clear description of the problem
   - Steps to reproduce
   - Expected vs actual behavior
   - Environment details (OS, Python version, etc.)

## Security Issues

For suspected vulnerabilities, use [private vulnerability reporting](https://github.com/zarc-labs/ZARC/security/advisories/new). See [SECURITY.md](SECURITY.md) for details.

## What We Can Help With

- Understanding requirements and architecture
- Running verification workflows
- Interpreting evidence and conformance status
- Integration questions for suppliers and recipients

## What We Cannot Help With

- Product acceptance decisions (these remain with the evidence owner)
- Proprietary implementation details from other organizations
- Legal or contractual interpretation
- Certification or compliance guarantees

## Response Time

Response times depend on maintainer availability. No service-level commitment is established.

## Community Resources

- [Code of Conduct](CODE_OF_CONDUCT.md)
- [Contributing Guide](CONTRIBUTING.md)
- [Governance](GOVERNANCE.md)
- [Glossary](docs/glossary.md)
