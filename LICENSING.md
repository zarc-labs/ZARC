# ZARC licensing policy

Maintainer direction, 2026-12-15: Apache-2.0 is the default for eligible new first-party software, specifications, documentation, tests and tooling. See [LICENSE](LICENSE). Apply SPDX-License-Identifier: Apache-2.0 only after confirming authority and provenance.

Existing files retain their applicable original licenses until individually cleared and explicitly relicensed. The original project MIT grant and copyright notice are preserved verbatim in [LICENSE-MIT](LICENSE-MIT); retain that notice when redistributing applicable legacy material. Existing MIT headers are not overridden by this policy. Third-party assets, code, dependencies and notices retain their own terms. Published tags, controlled baselines and evidence remain unchanged.

Before migrating an existing artifact, record its origin, applicable license, copyright holders and authority to relicense (including patent rights where applicable). Preserve required notices, update SPDX and package metadata consistently, and verify build, distribution, SBOM and publication behavior. Unresolved rights block relicensing, not the use of material under its existing grant.

## Migration evidence

The owner declaration and exclusions are recorded in [the 2026-12-12 licensing closure record](docs/governance/licensing-closure-2026-12-12.json). The existing [REUSE annotations](REUSE.toml) retain MIT coverage for legacy material; explicitly cleared or newly authored files may use Apache-2.0. Both standard license texts are available under `LICENSES/`. The preserved original MIT grant is in `LICENSE-MIT`. The whole-tree licensing inventory is a review queue, not proof of rights or release qualification.
