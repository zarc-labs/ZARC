# Security reporting

Report suspected vulnerabilities through [GitHub private vulnerability reporting](https://github.com/zarc-labs/ZARC/security/advisories/new), which is enabled for this repository (verified 2026-12-17). Include the affected commit, scope, and sanitized reproduction information. Keep credentials, supplier exports, and vehicle data out of public issues.

Dependabot security updates and secret scanning with push protection are enabled on the repository; security-relevant dependency drift is reported through the same private channel when it affects a controlled artifact.

## Supported versions

| Artifact | Version | Support posture |
| --- | --- | --- |
| Software package (`pyproject.toml`) | 6.0.1 | Declared product version of `zarc-engineering` at the frozen engineering baseline, moved from `6.0.0` on 2026-12-31 for the directed component releases. The current value is a declaration in the packaging metadata only: before the release act below, this row asserted no release-shaped tag here, and no GitHub Release or distribution artifact either. Re-measured 2026-12-31 with `git ls-remote --tags origin 'refs/tags/v*'` → `v1.0.0`, `v6.0.0` only, so the newest release-shaped tag still names the superseded declaration; that tag is unsigned (`git tag -v v6.0.0` records no signature, which supersedes the earlier "no tag" wording of this row) and carries no release, artifact or acceptance claim. The only published GitHub Release remains `v1.0.0` — the annotated tag and a GitHub Release carrying eight assets, among them `zarc_engineering-1.0.0-py3-none-any.whl`, an sdist, a certified distribution archive, a dependency SBOM and checksum sums — recorded on 2026-12-18; the Release is titled an unsigned engineering candidate, not an acceptance. Standalone wheel installation remains unsupported because the candidate reads controlled schemas and fixtures from a full checkout, so the current default branch is what carries support; product acceptance remains NOT RUN. **Dated correction, 2026-12-31T04:41Z (release act):** the "no tag names it / only Release is v1.0.0" reading is superseded — annotated tag `v6.0.1` (object `5fba3ac02ccb8c100f9aa852929db90937339123`, unsigned: `git verify-tag v6.0.1` records no signature) peels to `cff09ef6ea69cde7400375b598a6e9520d37e0fa` and GitHub Release [v6.0.1](https://github.com/zarc-labs/ZARC/releases/tag/v6.0.1) (id `504915331`, `published_at 2026-12-31T04:41:18Z`) carries eight CI-produced assets, their distribution `SHA256SUMS` verified (`sha256sum -c`, exit 0); the distribution remains **unsigned** per its own `provenance/signature-status.json` (`"signed": false`, reason: no signing secret is provisioned, the job-local key is discarded), so no signature, review or acceptance is asserted by the act and `v6.0.0`/`v1.0.0` are un-moved. The re-measurement sentences above are preserved as the record of the state they measured. |
| Requirements revision | 3.0.0 terminology revision (382 requirements, 46 clauses) | Maintainer decision recorded 2026-12-08; formal requirements signing, independent review, and freeze remain outstanding. |
| Historical signed requirements baseline | `requirements-v3.0.0` at commit [`ceec6f61`](https://github.com/zarc-labs/ZARC/commit/ceec6f61860ffd3cd5a6f7ee27c678ae7d284592) | Historical record, addressed by commit and tree. The pre-1.0.0 tag namespace was retired on 2026-12-18, so this name is an identifier and not a resolvable ref; reports against it are accepted for completeness but it is not an active baseline. |

Security reports are accepted against the current default branch and against any controlled requirements artifact listed above. Because product acceptance remains NOT RUN and no deployment of the published `v1.0.0` artifact is in operation, there is no backport or patch-release lane; a confirmed finding is dispositioned on the current default branch.

## Expected response window

- Acknowledgement of a complete report: within 7 days.
- Initial assessment (severity, scope, and affected surface): within 14 days of acknowledgement.
- Disposition: confirmed findings are recorded with the authority that owns them and remediated on the current default branch; reports that cannot be reproduced or fall outside the controlled scope are closed with a stated reason.

These windows are reporting expectations for this engineering repository at its declared product version `zarc-engineering` 6.0.1, not a service-level commitment for an operated product.

Report security and evidence-scope concerns separately from product acceptance. The [3.0.0 baseline](docs/requirements/README.md) records the current requirements scope.