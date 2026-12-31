# Security reporting

Report suspected vulnerabilities through [GitHub private vulnerability reporting](https://github.com/zarc-labs/ZARC/security/advisories/new), which is enabled for this repository (verified 2026-12-17). Include the affected commit, scope, and sanitized reproduction information. Keep credentials, supplier exports, and vehicle data out of public issues.

Dependabot security updates and secret scanning with push protection are enabled on the repository; security-relevant dependency drift is reported through the same private channel when it affects a controlled artifact.

## Supported versions

| Artifact | Version | Support posture |
| --- | --- | --- |
| Software package (`pyproject.toml`) | 6.0.1 | Declared product version of `zarc-engineering` at the frozen engineering baseline, moved from `6.0.0` on 2026-12-31 for the directed component releases. The current value is a declaration in the packaging metadata only: until a tag names it no tag for it is asserted here, and no GitHub Release or distribution artifact is asserted for it. Re-measured 2026-12-31 with `git ls-remote --tags origin 'refs/tags/v*'` → `v1.0.0`, `v6.0.0` only, so the newest release-shaped tag still names the superseded declaration; that tag is unsigned (`git tag -v v6.0.0` records no signature, which supersedes the earlier "no tag" wording of this row) and carries no release, artifact or acceptance claim. The only published GitHub Release remains `v1.0.0` — the annotated tag and a GitHub Release carrying eight assets, among them `zarc_engineering-1.0.0-py3-none-any.whl`, an sdist, a certified distribution archive, a dependency SBOM and checksum sums — recorded on 2026-12-18; the Release is titled an unsigned engineering candidate, not an acceptance. Standalone wheel installation remains unsupported because the candidate reads controlled schemas and fixtures from a full checkout, so the current default branch is what carries support; product acceptance remains NOT RUN. |
| Requirements revision | 3.0.0 terminology revision (382 requirements, 46 clauses) | Maintainer decision recorded 2026-12-08; formal requirements signing, independent review, and freeze remain outstanding. |
| Historical signed requirements baseline | `requirements-v3.0.0` at commit [`ceec6f61`](https://github.com/zarc-labs/ZARC/commit/ceec6f61860ffd3cd5a6f7ee27c678ae7d284592) | Historical record, addressed by commit and tree. The pre-1.0.0 tag namespace was retired on 2026-12-18, so this name is an identifier and not a resolvable ref; reports against it are accepted for completeness but it is not an active baseline. |

Security reports are accepted against the current default branch and against any controlled requirements artifact listed above. Because product acceptance remains NOT RUN and no deployment of the published `v1.0.0` artifact is in operation, there is no backport or patch-release lane; a confirmed finding is dispositioned on the current default branch.

## Expected response window

- Acknowledgement of a complete report: within 7 days.
- Initial assessment (severity, scope, and affected surface): within 14 days of acknowledgement.
- Disposition: confirmed findings are recorded with the authority that owns them and remediated on the current default branch; reports that cannot be reproduced or fall outside the controlled scope are closed with a stated reason.

These windows are reporting expectations for this engineering repository at its declared product version `zarc-engineering` 6.0.1, not a service-level commitment for an operated product.

Report security and evidence-scope concerns separately from product acceptance. The [3.0.0 baseline](docs/requirements/README.md) records the current requirements scope.