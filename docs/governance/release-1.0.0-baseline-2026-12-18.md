<!-- SPDX-License-Identifier: Apache-2.0 -->
# Release 1.0.0 baseline record — 2026-12-18

Provenance: `DELEGATED_AGENT_EXECUTED_2026-12-18`.

Status: Record of an executed engineering directive. Not an approval, not a
certification, and not a publication act.

Authority: the project owner directed, on 2026-12-18, that `1.0.0` become the single
product version across the three repositories and their internal documents, that the
pre-1.0.0 tag namespace be deleted outright, and that every file be investigated to
establish one source of truth before the next milestone. The owner further directed
that the repositories be worked, built, fixed, tested and run until release-ready,
using GitHub Actions as the build and verification authority rather than local builds.
Execution was delegated to the agent estate; this document is the delegation's anchor.

## 1. The single-source-of-truth contract

One declaration per repository holds the product version. Every other appearance of
the product version either derives from it at build time or is validated against it by
a test that fails closed. No aggregate "release card" file was created: an extra file
restating the version would be a second authority, which is the condition this
programme exists to remove.

| Repository | Authority site | Derives | Validated by |
| --- | --- | --- | --- |
| ZARC | `version` in the `[project]` table of `pyproject.toml` | `src/engineering/local_exchange/__init__.py` resolves package metadata, falling back to the same `pyproject.toml` line when the distribution is not installed | `tests/test_release_version_consistency.py` |
| ZARC Studio | `"version"` in `package.json` | `sdk/sdk-manifest.json` via `tools/de-sdk-package.mjs`, `docs/software-bill-of-materials.json` via `tools/w3-delivery-sbom.mjs` | `tests/product-version-authority.test.mjs` |
| OAIF | `project(OAIFReview VERSION …)` in `CMakeLists.txt` | `cmake/OAIFReviewConfig.cmake.in` through `@OAIFReview_VERSION@` substitution at configure time | `test_single_product_version_authority` in `tests/test_semantic_release_scope.py` |

The gates assert three things beyond agreement: the authority is a bare `X.Y.Z` with no
prerelease suffix, the human-readable displays equal the authority, and the newest
`CHANGELOG.md` release heading equals the authority.

## 2. Version namespaces

Several unrelated numeric identities coexist in this estate and share digits by
coincidence. They are named rather than merged, and only the product namespace was
bumped. Any future sweep must respect this table; a sweep that renumbers a non-product
namespace falsifies evidence.

| Namespace | Examples | Rule on 1.0.0 |
| --- | --- | --- |
| PRODUCT | `zarc-engineering 1.0.0`, ZARC Studio `1.0.0`, OAIF interface library `1.0.0` | Collapsed to `1.0.0` everywhere, from one authority each |
| SCHEMA | `zarc.requirement-test-trace/1`, `zarc.assessment-pin-drift-ledger/1`, `urn:oaif:` schema `$id`s | Untouched; these are contract revisions with their own compatibility semantics |
| NORMATIVE | the `5.0.0` requirements and architecture directories, `requirements-v5.0.0` as a historical baseline name, the `oaif/1.0.0` specification contract revision | Untouched; a product release does not re-version a requirements revision or a specification baseline |
| DEPENDENCY | the OAIF review candidate `0.1.0-candidate.1`, `simulation/**/package.xml`, SHA-pinned GitHub Actions | Untouched; these name other projects' artifacts or immutable upstream identifiers |
| EVIDENCE | dated registers under `docs/governance/`, digest and measurement records, `evidence/**` | Untouched; rewriting a recorded value to match a new version number would fabricate history |
| PIN | `.github/zarc-studio-pin.json`, `runtime/native-host-revision.txt`, blob pins | Untouched by the sweep; advanced only by their own refresh procedures against a green tip |

## 3. Tag namespace retirement

On 2026-12-18 every tag in all three code repositories was deleted, so that a `1.0.0`
tag could later be cut as the organization's first release from a clean namespace. The
measured consequences, all repaired:

- `docs/verify_requirements_5.py` no longer resolves a tag name. It asserts that each
  historical baseline commit resolves as a commit **and** that its tree matches a
  recorded tree digest. A pinned tree states a stronger immutability claim than a ref
  that a later push could repoint.
- The generated portal (`src/website/`) addressed a historical baseline by tag in four
  live code paths and produced dead `releases/tag/...` URLs in six places. Those now
  cite the commit recorded in `docs/architecture/5.0.0/baseline.json`.
- `generate_independent_review_pack.py` read `previous_requirements_commit` by
  resolving a tag at runtime; it now reads the commit recorded in the architecture
  baseline document, which is the single source for that fact.
- Documentation that asserted published tags was corrected in
  `README.md`, `SECURITY.md`, `CHANGELOG.md`, `docs/guides/website-guide.md` and
  `docs/verification/configuration-control.md`.

No content was lost by the deletion. Each historical *baseline* tag named a commit that
is an ancestor of the current default branch of its repository, verified per tag on
2026-12-18: `v0.1.0`, `requirements-v1.0.0`, `requirements-v1.1.0` and
`requirements-v5.0.0` in ZARC, and `v0.3.0-rc.1` in ZARC Studio. The commits survive in
branch history; only the names are gone, and every reference to them now resolves by
commit. The active baseline `5.0.0-terminology-draft.1` was never tagged at all —
`docs/architecture/5.0.0/baseline.json` records `tag: null` for it — so no claim depends
on a tag for the current revision.

Separately, the `archive/2026-12-18/*` rescue tags — 98 tag names over 59 distinct
commits (25 in ZARC, 23 in ZARC Studio, 11 in OAIF) — carried work that was **not**
reachable from any branch. Deleting the tag namespace unpinned them. They were
re-anchored on 2026-12-18 as 59 `refs/rescue/*` pins in the maintainer's local clones
and as three bundles in `estate-recovery-2026-12-18/`, and all 98 census targets were
re-verified as reachable from a rescue ref. This is an open exposure, not a closed one:
those objects exist only on one machine, and a `git gc --prune=now` in a clone would
discard any copy not covered by a rescue ref. The remedy is to publish them as ordinary
branches, which is deliberately **not** done here because it would re-introduce
non-`main`/`pre-main` refs into an estate the owner asked to keep pruned. It is listed
in section 6 as an owner decision.

## 4. What 1.0.0 is

The frozen engineering baseline at the revision that the consolidated verification
workflow certifies green on the default branch of each repository: the controlled 5.0.0
requirements revision, the draft architecture package, the H0 synthetic host prototype
and engineering services, the portable native runtime, the local-first Studio
workbench, the candidate Renode, QEMU and SIL Kit verification fixtures, and the OAIF
interface library with its draft contracts, IDL, schemas and test vectors.

It is a packaging and configuration-management identity. It gives the engineering
tooling a versioned, referenceable name.

## 5. What 1.0.0 does not claim

These non-claims are load-bearing. A version number is not an approval, and this
section is the reason the estate records `NOT RUN`, `NOT RECORDED` and `NOT REVIEWED`
rather than substituting a number for a judgement.

- **No published artifact and no release.** No `1.0.0` tag, GitHub Release, wheel,
  installer, deployment package or binary exists. Publication is a separate authorised
  step. Standalone wheel installation remains unsupported because the tools read
  controlled schemas and fixtures from a full checkout.
- **Product acceptance NOT RUN; conformance C0.** Reaching a version number is not an
  acceptance decision.
- **No independent review.** Recorded maintainer decisions are internal. Registers keep
  `NOT REVIEWED` and `NOT RECORDED` where that is the state, and no reviewer, review
  date or approval disposition was authored during this programme.
- **No conformity or certification claim.** Nothing here asserts ASPICE, ISO 26262,
  ISO/SAE 21434, SOTIF, or any other certification or industry recognition.
- **Hardware not qualified.** Target ECU, board, host and production hardware
  qualification remains open. Runtime evidence in these trees is synthetic, fixture,
  simulated or host-reference only, and a skipped test is not a passed test.
- **OAIF has no normative admission.** `normative_admission` remains `false`; the eight
  release admission decisions stay `NOT RECORDED`; production qualification stays
  `NOT QUALIFIED / NOT AUTHORIZED FOR PRODUCTION RELEASE`; the production preflight
  still exits non-zero by design and CI requires that refusal. The estate's
  `synchronized_release_group` stays `NOT_FORMED` because forming it would assert an
  authorisation that has not been given.
- **The signing material is unresolved.** `signing-keys-studio/` in the workspace holds
  a private key used for earlier Studio release signing. It is flagged, not committed
  and not deleted; rotating or formally dispositioning that key material is an owner
  action.

## 6. Remaining steps to publish

Verified state and outstanding owner decisions. Current branch tips are not recorded
here because they move; read them with
`gh api repos/zarc-labs/<repo>/branches/main --jq .commit.sha`.

1. Each repository's default branch carries a green consolidated verification run for
   the revision it points at. ZARC and ZARC Studio certify on pushes to `main`, so a
   promotion is the verdict; OAIF certifies on both `main` and `pre-main`.
2. The cross-repository pins agree: ZARC `.github/zarc-studio-pin.json` pins a Studio
   `main` revision that passed its own consolidated run, within the declared lag
   tolerance, and any Studio workflow that builds a historical ZARC revision pins one
   whose verification scripts do not depend on the retired tag namespace.
3. The owner authorises cutting `1.0.0` per repository. Tags are annotated, point at
   the green certified commit, carry delegated-agent provenance in the message body,
   and are never moved afterwards: repointing a published tag rewrites shared state.
4. Only after 3, a GitHub Release per repository, with release notes drawn from the
   `1.0.0` changelog entry and repeating section 5.
5. Decide the disposition of the 98 rescue-pinned unreachable commits from section 3:
   publish as branches, retain as bundles only, or discard after a per-commit
   adjudication.
6. Decide whether the `integration` layer declaration and the requirements baseline
   freeze proceed; both predate this programme and remain owner decisions.

## 7. Method note

The sweep was executed by parallel read-only investigation followed by per-repository
implementation, with one rule applied throughout: a prior ledger is a claim, not a
measurement. Two investigation registers were found to name files, tools and counts
that do not exist in the repositories they surveyed, so every change in this programme
is grounded in a command run against the repository being changed, and every "no other
occurrences" statement is the result of a grep that was shown to be capable of matching
at all.
