# Security reporting

Report suspected vulnerabilities through [GitHub private vulnerability reporting](https://github.com/zarc-labs/ZARC/security/advisories/new), which is enabled for this repository (verified 2026-12-17). Include the affected commit, scope, and sanitized reproduction information. Keep credentials, supplier exports, and vehicle data out of public issues.

Dependabot security updates and secret scanning with push protection are enabled on the repository; security-relevant dependency drift is reported through the same private channel when it affects a controlled artifact.

## Supported versions

| Artifact | Version | Support posture |
| --- | --- | --- |
| Software package (`pyproject.toml`) | 0.1.0 | Development baseline. No released software artifact, wheel, or deployment package exists, so no version of the software is in supported operation. |
| Requirements revision | 5.0.0 terminology revision (382 requirements, 46 clauses) | Maintainer decision recorded 2026-12-08; formal requirements signing, independent review, and freeze remain outstanding. |
| Historical signed release | `requirements-v5.0.0` | Historical record. Tags are never moved or rewritten; reports against it are accepted for completeness but it is not an active baseline. |

Security reports are accepted against the current default branch and against any controlled requirements artifact listed above. Because no product is in operation, there is no backport or patch-release lane; a confirmed finding is dispositioned in the development baseline.

## Expected response window

- Acknowledgement of a complete report: within 7 days.
- Initial assessment (severity, scope, and affected surface): within 14 days of acknowledgement.
- Disposition: confirmed findings are recorded with the authority that owns them and remediated in the development baseline; reports that cannot be reproduced or fall outside the controlled scope are closed with a stated reason.

These windows are reporting expectations for this pre-release engineering repository, not a service-level commitment for an operated product.

Report security and evidence-scope concerns separately from product acceptance. The [5.0.0 baseline](docs/requirements/5.0.0/README.md) records the current requirements scope.