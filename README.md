# ZARC | Automotive software engineering and verification

![ZARC — Open engineering for software-defined vehicles](website/assets/zarc-hero.webp)

*Concept artwork illustrating the project vision; not a product screenshot or acceptance claim.*

[![Default license: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE) [![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/) [![Main verification](https://github.com/zarc-labs/ZARC/actions/workflows/main-verification.yml/badge.svg)](https://github.com/zarc-labs/ZARC/actions/workflows/main-verification.yml) [![Software 7.0.0](https://img.shields.io/badge/version-7.0.0-blue.svg)](pyproject.toml) [![Requirements 3.0.0](https://img.shields.io/badge/requirements-3.0.0-blue.svg)](docs/requirements/README.md)

## Quickstart

A full Git checkout of the history, Python 3.10+, OpenSSH and Poppler — the publication
gates were validated against the `poppler-utils 24.02.0-1ubuntu9.11` build CI installs
from `.github/dependencies/verification-poppler-lock.txt`, and `tests/test_terminology_inventory.py`
fails if this line drifts from that lock. The gates record which `pdftotext` actually ran
and refuse a non-Poppler front-end by name: Xpdf and mupdf-tools do not accept the same
input forms and disagree at wrapped table cells, so a different front-end earlier on
`PATH` would silently change the extracted text and therefore the verdict. The `zarc-engineering`
wheel installs on the declared interpreter floor and the packaging gate executes its installed
console surface (`zarc --help`, `zarc list`). An installed wheel supports the console surface only;
the verification commands below read controlled schemas, fixtures and repository documents that no
wheel ships, so run them from a checkout; see
[the packaging boundary](docs/guides/python-packaging-boundary.md). Some advertised surfaces are
Linux-only and need a pinned toolchain: see [Surface prerequisites and platform reach](docs/guides/surface-prerequisites.md)
before assuming a command runs on your host.

```sh
export PYTHONPATH="$PWD/src:$PWD"   # PowerShell: $env:PYTHONPATH = "$PWD/src;$PWD"
python -m engineering requirements verify
python -m engineering architecture trace --check
python -m engineering architecture verify
python -m engineering publication check-terminology --enforce --out "build/terminology-audit-$(git rev-parse --short HEAD).json"
```

The terminology audit never overwrites an existing report or a tracked path, so give each run its own `--out`; the refusal message names the remedy. Use a new file name when you re-run at the same revision.

The full workspace-verification, publication-build and local-portal commands are under [Verify the workspace](#verify-the-workspace); the full Python test campaign is under [Full Python verification campaign](#full-python-verification-campaign).

The distribution declares no required runtime dependency: installing the wheel pulls the wheel and nothing else, because every third-party import in the installed surface except two sits inside the function that needs it. What those commands run against is provisioned from the hash-pinned manifests under `.github/dependencies/`, and `[project.optional-dependencies]` restates three of them (`verification`, `coverage`, `mdf`) under pip-side names. The map from command group to manifest, including the eleven adapter libraries that have no manifest here at all, is in [Python packaging boundary](docs/guides/python-packaging-boundary.md).

## Status and claims

This section is the single record of the project's claim boundaries; the sections below link here.

- **Software version.** The packaging metadata declares the product version of the frozen engineering baseline: `zarc-engineering 7.0.0` in `pyproject.toml`, the single authoritative product-version declaration that every other display derives from or is validated against. The authority moved from `6.0.0` to the value named above on 2026-12-31, for the directed component releases, and that number was, before the release act below, a packaging declaration only: this sentence asserted no release-shaped tag for it, and no GitHub Release or distribution artifact either. Re-measured on 2026-12-31 with `git ls-remote --tags origin 'refs/tags/v*'` (returns `v1.0.0` and `v6.0.0`) and `git for-each-ref refs/tags`: the annotated tag object `d165d12efc136c7d10ab4215bbea48a1639d3cbd` peels to commit `53480e6b13dac13c82e71ec25f568f5e9b4860e9`, which is an ancestor of this branch, and `git tag -v v6.0.0` records no signature — so the tag is an unsigned agent-authored marker, not a release, and it names the superseded declaration rather than the current one. The only published GitHub Release remains `v1.0.0` (`gh release view v1.0.0 -R zarc-labs/ZARC --json assets` → 8 assets) — the annotated tag and a GitHub Release carrying those eight assets, among them `zarc_engineering-1.0.0-py3-none-any.whl`, an sdist, a distribution archive (unsigned candidate), a dependency SBOM and checksum sums, recorded on 2026-12-18. The Release is titled an unsigned engineering candidate: it is not a code review, not an independent assessment and not a product acceptance, and no reviewer, review date or approval disposition is claimed for it. The distribution archive carries no certification: [verify-distribution-packaging.yml](.github/workflows/verify-distribution-packaging.yml) records signing, provenance attestation and publication as NOT CONFIGURED and states that the retained digests are unsigned. The software version (`zarc-engineering 7.0.0`) is independent of the requirements revision (`3.0.0`); see the [changelog](CHANGELOG.md) and the [release baseline record](docs/governance/release-1.0.0-baseline-2026-12-18.md) for the earlier declaration that was actually published. **Dated correction, 2026-12-31T04:41Z (release act):** the "declaration only" reading above is superseded — the annotated tag `v6.0.1` (object `5fba3ac02ccb8c100f9aa852929db90937339123`) now peels to commit `cff09ef6ea69cde7400375b598a6e9520d37e0fa`, the exact promoted-`main` tip this page sits on, and GitHub Release [v6.0.1](https://github.com/zarc-labs/ZARC/releases/tag/v6.0.1) (id `504915331`, `published_at 2026-12-31T04:41:18Z`) carries eight CI-produced assets at that revision, their distribution `SHA256SUMS` verified (`sha256sum -c`, exit 0) and `BUILD_SHA` naming the tagged commit. The tag is annotated but unsigned, and the distribution stays **unsigned** per its own `provenance/signature-status.json` (`"signed": false`; the job-local key is discarded, the repository provisions no signing secret). The release asserts no review, approval, signature or acceptance, and `v6.0.0`/`v1.0.0` remain published and un-moved; the `v6.0.0` re-measurement sentences above are preserved as the record of the state they measured, not deleted. **Dated correction, 2027-01-01 (7.0.0 ecosystem baseline):** the authority above now declares `zarc-engineering 7.0.0`, and no tag naming that version is asserted by this repository: re-measured today with `git ls-remote --tags origin 'refs/tags/v*'` the release-shaped namespace returns two refs naming only `v6.0.1`, so the `v1.0.0` and `v6.0.0` tags named above no longer exist on origin and `gh api repos/zarc-labs/ZARC/releases/tags/v1.0.0` (and the same call by id `488611360`) returns HTTP 404. The only published GitHub Release is therefore `v6.0.1` (id `504915331`, eight CI-produced assets at `cff09ef6`), which means the published bytes are one product version behind the declaration; the gap is recorded as an open owner decision in `docs/governance/release-identity-2026-12-25.json` rather than closed here, because cutting a `v7.0.0` tag and Release is an owner release action this page does not take. The local clone still lists the two removed tags and pruning them is a maintainer act. Signing is unchanged: `v6.0.1` is annotated but unsigned and its own `provenance/signature-status.json` records `"signed": false`, so no signature, review, independent assessment, product acceptance or qualification is asserted by any of the above. The readings preserved above are the record of the state each measured, not current state.
- **Approval state.** The project owner recorded approval of the engineering deliverables at the reviewed source snapshot on 2026-12-08 ([maintainer decision](docs/architecture/baseline.json), [review record](docs/architecture/review-record.md)). Formal requirements signing, independent review and formal freeze remain outstanding.
- **Product acceptance.** Product acceptance remains `NOT RUN` and conformance C0. This active tree contains the controlled requirements, draft architecture, H0 synthetic host prototype, engineering services, portable native runtime, and candidate Renode, QEMU and SIL Kit verification fixtures. Those virtual fixtures are unexecuted candidates: `simulation/evidence-claims.json` holds 44 claims with `retention_summary.in_tree_artifact_bindings` 0 and `external_ci_run_bindings` 3, its first unresolved blocker records that the Linux lab campaign for ZARC-REV-000006 has not been demonstrated once with retained evidence, and the paired VHL review records 0 of 12 completion on a Linux-only path. Their integration into main is for development, not independent architecture approval, physical validation or requirement acceptance. See the [integration status](docs/verification/integration-status.md) and the [physical replacement review](docs/verification/vhl-physical-replacement-review.md).
- **OAIF.** The [offline consumers](docs/oaif-consumption.md) retain a pinned historical declaration authority and a separate edition 6 candidate path. The candidate uses exact specification and verifier revisions for the Genesis campaign. Neither path authorizes a product cutover or establishes independent qualification.
- **ZARC-Studio.** Existing executable Studio-related paths remain available during migration until their replacement and regression evidence are established. No product acceptance status changes.
- **Verification campaigns.** A prerequisite failure means the full campaign was not run; a skipped test is not a passed test. The full Python campaign command is not a substitute for the dedicated native and provider campaigns or for independent qualification. The selected five-node native project execution is an engineering candidate, not product qualification.
- **Artwork.** The hero image above is concept artwork illustrating the project vision; it is not a product screenshot or acceptance claim.
- **Governance.** Scope approval and a successful merge do not establish product acceptance.

ZARC at requirements revision 3.0.0 defines a vendor-neutral way for automotive suppliers and recipients to exchange engineering evidence using their existing tools. The project owner recorded approval of the engineering deliverables at the reviewed source snapshot on 2026-12-08. See the [maintainer decision](docs/architecture/baseline.json) and [review record](docs/architecture/review-record.md). Formal requirements signing, independent review and formal freeze remain outstanding (see [Status and claims](#status-and-claims)).

## Explore ZARC

ZARC is an open-source engineering project for software-defined vehicle (SDV) development, supplier interoperability, embedded software and requirements traceability. The project provides controlled engineering documentation, candidate portable runtime software and virtual verification fixtures for engineers evaluating automotive software architectures.

For visual vehicle engineering, synthetic vehicle simulation and signal exploration, see the separate [ZARC Studio project](https://github.com/zarc-labs/ZARC-Studio) and its [public information site](https://zarc-labs.github.io/ZARC-Studio/). Explore both projects at [ZARC Labs](https://github.com/zarc-labs).

| Start here | Source |
| --- | --- |
| Read or search the requirements | [Engineering portal](https://zarc-labs.github.io/ZARC/) |
| Inspect the controlled register and approval | [Requirements, clauses and trace](docs/requirements/README.md) |
| Review the 3.0.0 system architecture (maintainer decision recorded) | [Architecture package](docs/architecture/README.md) |
| Review confirmed strategic decisions and their boundaries | [Owner decision register](docs/architecture/owner-decisions.json) |
| Review implementation and design | [Development plan](docs/overview/development-plan.md) · [Engineering work packages](docs/design/engineering-services/work-packages.md) · [H0 detailed design](docs/design/local-engineering/README.md) · [Contributing](CONTRIBUTING.md) |
| Review paired virtual engineering verification | [Engineering closure snapshots](docs/governance/engineering-closure-status.md) |
| Run candidate virtual tests (Linux only; no retained execution evidence) | [Renode verification](simulation/renode/README.md) |
| Operate the public portal | [Website operations](docs/guides/website-guide.md) |

This active tree contains the controlled requirements, draft architecture, H0 synthetic host prototype, engineering services, portable native runtime, and candidate Renode, QEMU and SIL Kit verification fixtures. The virtual fixtures are candidates in the strict sense: none of the 44 claims in `simulation/evidence-claims.json` has an in-tree artifact binding, only 3 have an external CI run binding, and the paired VHL review records `0/12` completion for a Linux-only path. Their integration into main is for development; product acceptance remains `NOT RUN` and conformance C0, and the full claim boundary is recorded in [Status and claims](#status-and-claims). See the [integration status](docs/verification/integration-status.md).

## OAIF and interface authority

[OAIF — Open Automotive Interface Framework](https://github.com/zarc-labs/OAIF) is the proposed independent upstream framework for reviewed, rights-cleared public automotive interface specifications and conformance contracts. ZARC is a reference runtime and engineering implementation; ZARC-Studio provides engineering tooling and virtual environments. OAIF is intended to be consumable without either product checkout.

ZARC retains its current product/runtime contract authority until a controlled cutover. The [OAIF release consumer](docs/oaif-consumption.md) reads the pinned normative release offline for declaration validation, canonicalisation, the published conformance corpus and declarative bindings, and refuses unsupported syntax instead of widening the dialect. The [controlled transition](https://github.com/zarc-labs/ZARC/issues/1231) still requires rights clearance, verified consumer compatibility and rollback before retirement of duplicate authoring authority. No hardware, interoperability or product qualification is asserted (see [Status and claims](#status-and-claims)).

## ZARC-Studio separation

[ZARC-Studio](https://github.com/zarc-labs/ZARC-Studio) is the intended home for the engineering UI, virtual vehicle and ECU orchestration, simulated environments, and integration campaigns. ZARC remains the source of product requirements, runtime, public interfaces, and product verification. The [migration boundary and retirement gates](docs/design/local-engineering/studio-separation.md) describe the staged cutover. Existing executable Studio-related paths remain available during migration until their replacement and regression evidence are established. No product acceptance status changes (see [Status and claims](#status-and-claims)).

## Engineering standards

All tracked content must follow the [terminology standard](docs/standards/terminology.md), [naming conventions](docs/standards/naming-conventions.md) and [glossary](docs/glossary.md). The audit records unresolved terminology review items.

## Verify the workspace

Use a full Git checkout of the history, Python 3.10+, OpenSSH and Poppler. The table in
[Surface prerequisites and platform reach](docs/guides/surface-prerequisites.md) names what each additional
campaign needs beyond these, including the Linux-only Renode and full Python campaigns. From the
repository root set the source path before running engineering workflows. In a POSIX shell use
`export PYTHONPATH="$PWD/src:$PWD"`; in PowerShell use `$env:PYTHONPATH = "$PWD/src;$PWD"`. An installed
wheel gives the importable `engineering` and `website` packages and the `zarc` command surface, which is
what the packaging gate installs and executes. An installed wheel supports the console surface only;
the commands that read controlled schemas, fixtures and repository documents still need the checkout,
because no wheel ships them. The software version
(`zarc-engineering 7.0.0`, declared in `pyproject.toml`) is independent of the requirements revision
(`3.0.0`). See [development environment](docs/design/local-engineering/DD-008-development-environment.md).

```sh
python -m engineering requirements verify
python -m engineering architecture trace --check
python -m engineering architecture verify
python -m engineering publication check-terminology --enforce --out "build/terminology-audit-$(git rev-parse --short HEAD).json"
python -m engineering publication verify-publications
python -m engineering publication build --output build/requirements-site
python -m engineering publication verify build/requirements-site
python -m http.server 8760 --bind 127.0.0.1 --directory build/requirements-site
```

### Full Python verification campaign

The commands above verify the controlled workspace and publication; they do not execute the full Python test inventory. The full discovery command below includes optional provider and browser tests and needs a provisioned Linux x86-64 runner (CPython 3.12, as used in the verification workflows), a full Git checkout, native build tools, working local TCP and Unix-domain sockets, and an actual Chromium installation, not merely a launcher on PATH. A restricted container that denies these socket operations cannot supply the corresponding execution results.

Use a dedicated Python environment and the same dependency inputs as [native review](.github/workflows/native-review.yml) and [requirement execution recording](.github/workflows/record-requirement-execution.yml). Keep installation reports with the test log:

```sh
mkdir -p build
python3.12 -m venv build/venv-verification
. build/venv-verification/bin/activate
export PYTHONPATH="$PWD/src:$PWD"
bash .github/scripts/provision-full-python-campaign.sh
```

Install the host build tools using [the CI provisioning script](.github/scripts/install-native-host-tools.sh) on its supported host. Provision a working Chromium executable discoverable as `chromium` (the Python browser tests explicitly use that name); a Playwright-managed browser download alone does not satisfy this lookup. Record the browser and Python package versions. The provisioning script resolves the full set of direct and transitive wheels together, records the candidate lock and resolver report, preserves the existing native wheel hashes, downloads the exact hashed wheel set, and installs it from the wheelhouse without index access. It retains the replay installation report and package check. The generated lock is a review candidate for this runner and revision; it is not an admitted or permanently pinned release lock. Keep the candidate lock and wheelhouse to reproduce that resolution rather than resolving again.

Run this prerequisite check and full test command from a clean repository checkout in the activated environment:

```sh
bash .github/scripts/full-python-campaign.sh
```

The shared campaign script retains the exact source revision, clean worktree status, runner details, browser version, package versions, prerequisite log and complete test log in a new `build/full-python-campaign` directory. The [native review workflow](.github/workflows/native-review.yml) provisions and runs the same script and retains its dependency installation reports. A prerequisite failure means the full campaign was not run; a skipped test is not a passed test. Additional native/provider campaigns use their dedicated verification workflows and toolchain provisioning. This command is not a substitute for those campaigns or for independent qualification (see [Status and claims](#status-and-claims)).

Use an empty output directory for each portal build; if `build/requirements-site` already contains a generated site, choose a new output directory and use that same path for verification and serving. Open [the local engineering portal](http://127.0.0.1:8760/).

The terminology audit scans the active requirements, Word and PDF publications as well as all other tracked files. Install Poppler (`pdftotext`) locally before running the audit. No signed or unsigned file is exempt from terminology review.

The default license for eligible new first-party ZARC material is [Apache-2.0](LICENSE). Existing material remains under its original applicable terms, including [MIT](LICENSE-MIT) for MIT-identified files, until rights and provenance have been reviewed and the individual artifact is explicitly relicensed. Prior grants, third-party notices, controlled baselines and published releases are preserved. See [licensing policy](LICENSING.md).

## Script retention

Standalone manual campaign launchers and report-generation scripts not required by the active CI workflows have been retired. The earlier commands remain available in the [pre-cleanup revision](https://github.com/zarc-labs/ZARC/tree/69bcacce7b4f9faa0a9d655793781e1e10d76ee9); historical review records may refer to them. Product source, test modules, CI support and portal tooling are retained.

## External collaboration

| Audience | Starting point |
| --- | --- |
| Decision-makers | [Executive summary](docs/overview/executive-summary.md) |
| OEM and supplier engineers | [Supplier adoption guide](docs/guides/supplier-adoption.md) |
| Developers | [Getting started](docs/guides/getting-started.md) |
| Quality and verification reviewers | [Source quality verification](docs/design/source-quality-verification.md) |
| AI-assisted development and provenance | [Candidate project disclosure](docs/verification/ai-development-provenance.md) |

See [governance](GOVERNANCE.md), [support](SUPPORT.md), [community standards](CODE_OF_CONDUCT.md), [change history](CHANGELOG.md), and [security reporting](SECURITY.md). The source package lives under `src/engineering/`, `src/runtime/` and `src/website/`; verification fixtures live under `simulation/` and `tests/`. The canonical engineering tooling is grouped under `src/engineering/tooling/`, with existing pipeline implementations under `src/engineering/pipeline/`. The standalone tools directory and compatibility entry points have been removed. CI provisioning scripts and dependency manifests are under `.github/scripts/` and `.github/dependencies/`. Run `python -m engineering --help` or `python -m engineering list`; see [Python tooling layout](docs/guides/python-tooling.md).

For the selected five-node native project, see [native project compilation and provisional observation](simulation/virtual-lab/native-project-execution.md). This is an engineering candidate, not product qualification (see [Status and claims](#status-and-claims)).

The [approved paired engineering work-package scope](docs/governance/engineering-work-packages.md) records the ten user-approved targets. The [revision-bound engineering closure status](docs/governance/engineering-closure-status.md) records remaining integration and qualification work. Scope approval and a successful merge do not establish product acceptance (see [Status and claims](#status-and-claims)).
