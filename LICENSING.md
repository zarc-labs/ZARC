# ZARC licensing policy

Maintainer direction, 2026-12-15: Apache-2.0 is the default for eligible new first-party software, specifications, documentation, tests and tooling. See [LICENSE](LICENSE). Apply SPDX-License-Identifier: Apache-2.0 only after confirming authority and provenance.

Existing files retain their applicable original licenses until individually cleared and explicitly relicensed. The original project MIT grant and copyright notice are preserved verbatim in [LICENSE-MIT](LICENSE-MIT); retain that notice when redistributing applicable legacy material. Existing MIT headers are not overridden by this policy. Third-party assets, code, dependencies and notices retain their own terms. Published tags, controlled baselines and evidence remain unchanged.

Before migrating an existing artifact, record its origin, applicable license, copyright holders and authority to relicense (including patent rights where applicable). Preserve required notices, update SPDX and package metadata consistently, and verify build, distribution, SBOM and publication behavior. Unresolved rights block relicensing, not the use of material under its existing grant.

## Migration evidence

The owner declaration and exclusions are recorded in [the 2026-12-12 licensing closure record](docs/governance/licensing-closure-2026-12-12.json). The existing [REUSE annotations](REUSE.toml) retain MIT coverage for legacy material; explicitly cleared or newly authored files may use Apache-2.0. Both standard license texts are available under `LICENSES/`. The preserved original MIT grant is in `LICENSE-MIT`. The whole-tree licensing inventory is a review queue, not proof of rights or release qualification.

## Package metadata declaration (recorded 2026-12-25, revision-bound)

Measured at revision `13d088773`: `pyproject.toml` now carries
`license = "Apache-2.0 AND MIT"` with `license-files = ["LICENSE", "LICENSE-MIT", "NOTICE"]`, so the
built distribution's own metadata names both grants. Before that line the same file declared no
licence at all — `grep -n -i license pyproject.toml` exited 1 — while the README badge advertised
"Default license: Apache-2.0", so a reader who only ever met this distribution through `pip show` or
an index page was told nothing about its terms.

The expression is a conjunction, not a choice. Apache-2.0 is the owner-directed default for cleared
material; the preserved original MIT grant covers the legacy first-party files the `REUSE.toml`
aggregate still holds until they pass LC-01-B/C screening (see "Dual-posture reconciliation" above).
Declaring Apache-2.0 alone would overstate how much of the tree is cleared.

No `License :: OSI Approved :: ...` classifier accompanies the expression: PEP 639 supersedes that
form and the build backend rejects the two together, measured on this host with setuptools 78.1.0 as
`setuptools.errors.InvalidConfigError: License classifiers have been superseded by license
expressions`. Re-measure the declaration with:

```sh
python -c "from setuptools.config.pyprojecttoml import apply_configuration
from setuptools.dist import Distribution
d = Distribution(); apply_configuration(d, 'pyproject.toml')
print(d.metadata.license_expression, d.metadata.license_files)"
```

which prints `Apache-2.0 AND MIT` and the three files named above.

Nothing in this section changes what any file is licensed under. `LICENSE`, `LICENSE-MIT`, `NOTICE`,
`LICENSES/`, `REUSE.toml`, the per-file SPDX headers and the clearance queue remain the authoritative
per-file record; this adds a distribution-level statement and no clearance, grant or approval.

## Dual-posture reconciliation (issue #1370, disposition 2026-12-17)

The `REUSE.toml` MIT aggregate annotation over `src/**` (and peer directories) is an intentional dual posture, not a conflict with the Apache-2.0 root license. REUSE precedence resolves per file: cleared, newly authored or owner-approved material carries an inline `SPDX-License-Identifier: Apache-2.0` header and/or an Apache-2.0 `override` annotation; the MIT aggregate is the fallback that applies only to legacy first-party files not yet cleared through the LC-01-B/C provenance screening, whose applicable grant is the preserved original MIT notice in `LICENSE-MIT`. Redistributions must therefore carry both the Apache-2.0 root license and the preserved MIT notice for applicable legacy material. The remaining uncleared `src/**/*.py` files stay under the aggregate until individually cleared; no standing count is published here because a count decays with every commit — use the re-measurement command in "Coverage posture" below and record a dated observation instead. Blanket header insertion without per-file provenance review is prohibited by the recorded migration constraints. Full reasoning, measured inventory and decision provenance: [license aggregate disposition record](docs/governance/license-aggregate-disposition-2026-12-17.md).

## Coverage posture

Re-measured 2026-12-17 at revision `27edbbcb`: 1035 of 1109 tracked Python files (93.3%) carry an inline `SPDX-License-Identifier`; the 74 remaining files stay under the aggregate MIT annotation pending per-file LC-01-B/C clearance. The [license clearance queue](docs/governance/license-clearance-queue.md) is the generated register of those files, with the measurement method and the clearance rules it inherits. The [NOTICE](NOTICE) file carries the Apache-2.0 grant together with the preserved MIT notice so that both postures travel with redistributions, as the dual-posture rule above requires.

## Re-measuring the coverage figure

The values in "Coverage posture" are dated observations for revision `27edbbcb`, not a
standing count this file maintains. Re-measure at any revision with the clearance queue's own
recorded method — a tracked `*.py` file counts as covered when its contents contain an
`SPDX-License-Identifier` line — by taking the set difference:

```sh
comm -13 <(git ls-files '*.py' | sort) <(git grep -l 'SPDX-License-Identifier' -- '*.py' | sort)
```

That prints the uncleared population; restrict it to `src/**/*.py` with
`| grep -c '^src/'` and count the whole tree with `| wc -l`.

Dated observation, 2026-12-24 at revision `27994bcd`: 1212 of 1286 tracked `.py` files carry
the marker, 74 do not, and 62 of those 74 are `src/**/*.py`.

Dated observation, 2026-12-24 at the same revision: the whole-tree uncleared count equals the
74 the register published for `27edbbcb`, because the tree gained 177 tracked `.py` files
between those revisions and every one of them carries the marker, so the population left to
clear did not grow. The `src/**/*.py` figure moved from 63 to 62 as files were individually
cleared.

## GitHub license detection vs the measured dual posture (recorded 2026-12-18, revision-bound)

GitHub's license inference for this repository reports a single license while the
repository measures a dual Apache-2.0/MIT posture. This divergence is real, expected and
left as-is deliberately; readers must not take the GitHub badge/API as the license
inventory. Measured at this policy's revision:

- GitHub API: `gh api repos/zarc-labs/ZARC --jq '.license.spdx_id'` -> `Apache-2.0`
  (one license value; the repository page renders the same single-license summary).
- Inline SPDX markers over tracked files (`grep -rl 'SPDX-License-Identifier: Apache-2.0'`
  -> 1579 files; `grep -rl 'SPDX-License-Identifier: MIT'` -> 109 files; 7 files carry
  both markers; 2660 tracked paths total). Marker counts are evidence of coverage, not a
  grant: the MIT aggregate in `REUSE.toml` covers uncleared files that carry no MIT
  header at all, so file counts alone understate the MIT-covered population.
- Earlier informal claims of an approximately 63/37 measured split are wrong at this
  revision: 63 is the count of remaining uncleared `src/**/*.py` files held under the MIT
  aggregate (see "Dual-posture reconciliation" above), not a percentage of the corpus.
  - Correction recorded 2026-12-24 at revision `27994bcd`: the 63 above was a present-tense
    count and re-measures to 62 at this revision; the conclusion this bullet defends — that
    the number is a file count and not a percentage of the corpus — is unchanged. The
    "Dual-posture reconciliation" section now refuses to carry a standing count at all; see
    "Re-measuring the coverage figure" for the command.

Why GitHub infers a single license, and what would change that: GitHub's detection reads
the root `LICENSE` file text; it does not evaluate `REUSE.toml`, `.gitattributes` or
per-file SPDX headers, and the API reports at most one license. As long as `LICENSE`
carries the Apache-2.0 text, the inferred badge will stay `Apache-2.0` regardless of the
MIT aggregate. Making GitHub's summary express the dual posture would require changing or
replacing the root `LICENSE` file — which is NOT done here and must not be done as a
cosmetic fix: the root Apache-2.0 grant is the recorded default license and changing it
would alter actual licensing, not presentation. The authoritative posture for consumers
is the combination of `LICENSE`, `LICENSE-MIT`, `NOTICE`, `REUSE.toml` and per-file SPDX
identifiers, with `docs/governance/license-clearance-queue.md` as the generated register.
No license file was created or modified by this section.
