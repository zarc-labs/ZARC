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
| ZARC | `version` in the `[project]` table of `pyproject.toml` | `src/engineering/local_exchange/__init__.py` reads the `[project]` version of **this checkout** first and consults installed distribution metadata only when no readable authority exists, i.e. when running from an installed wheel; the table also rejects a `version` key outside `[project]` or under another project name | `tests/test_release_version_consistency.py` |

The precedence order is load-bearing. Installed-metadata-first was tried and rejected: a
stale `zarc_engineering-0.1.0.dist-info` on a workstation then shadows the declared
authority, which defeats the purpose of having one. zarc-labs/ZARC#1476 fixed the order
and pinned the negative cases: a test patches the metadata reader to return `0.1.0` and
requires the resolver to ignore it, and a decoy `pyproject.toml` carrying a
`[build-system]` version or a foreign project `name` must raise rather than be read.
| ZARC Studio | `"version"` in `package.json` | `sdk/sdk-manifest.json` via `tools/de-sdk-package.mjs`, `docs/software-bill-of-materials.json` via `tools/w3-delivery-sbom.mjs` | `tests/product-version-authority.test.mjs` |
| OAIF | `__version__` in `oaif/__init__.py`, the one declared source of the candidate version | `governance/release-gates.json` `candidate_version`, every declared `format` constant and every `profile_version` constraint in `schemas/` | `tests/test_version_authority.py` |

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
| NORMATIVE | the `3.0.0` requirements and architecture directories, `requirements-v3.0.0` as a historical baseline name, the `oaif/1.0.0` specification contract revision | Untouched; a product release does not re-version a requirements revision or a specification baseline |
| DEPENDENCY | the OAIF review candidate `0.1.0-candidate.1`, `simulation/**/package.xml`, SHA-pinned GitHub Actions | Untouched; these name other projects' artifacts or immutable upstream identifiers |
| EVIDENCE | dated registers under `docs/governance/`, digest and measurement records, `evidence/**` | Untouched; rewriting a recorded value to match a new version number would fabricate history |
| PIN | `.github/zarc-studio-pin.json`, `runtime/native-host-revision.txt`, blob pins | Untouched by the sweep; advanced only by their own refresh procedures against a green tip |

## 3. Tag namespace retirement

On 2026-12-18 every **product** tag in all three code repositories was deleted, so that
a `1.0.0` tag could later be cut as the organization's first release from a clean
namespace; the same-day remote re-measurement recorded in
[`branch-consolidation-2026-12-16.md`](branch-consolidation-2026-12-16.md) (§ "Remote
re-measurement correction") found the `archive/2026-12-18/*` rescue namespace **still
live on all three remotes** — the deletion pass did not reach it. The
measured consequences, all repaired:

- `docs/verify_requirements.py` no longer resolves a tag name. It asserts that each
  historical baseline commit resolves as a commit **and** that its tree matches a
  recorded tree digest. A pinned tree states a stronger immutability claim than a ref
  that a later push could repoint.
- The generated portal (`src/website/`) addressed a historical baseline by tag in four
  live code paths and produced dead `releases/tag/...` URLs in six places. Those now
  cite the commit recorded in `docs/architecture/baseline.json`.
- `generate_independent_review_pack.py` read `previous_requirements_commit` by
  resolving a tag at runtime; it now reads the commit recorded in the architecture
  baseline document, which is the single source for that fact.
- Documentation that asserted published tags was corrected in
  `README.md`, `SECURITY.md`, `CHANGELOG.md`, `docs/guides/website-guide.md` and
  `docs/verification/configuration-control.md`.

No content was lost by the deletion. Each historical *baseline* tag named a commit that
is an ancestor of the current default branch of its repository, verified per tag on
2026-12-18: `v0.1.0`, `requirements-v1.0.0`, `requirements-v1.1.0` and
`requirements-v3.0.0` in ZARC, and `v0.3.0-rc.1` in ZARC Studio. The commits survive in
branch history; only the names are gone, and every reference to them now resolves by
commit. The active baseline `3.0.0-terminology-draft.1` was never tagged at all —
`docs/architecture/baseline.json` records `tag: null` for it — so no claim depends
on a tag for the current revision.

Separately, the `archive/2026-12-18/*` rescue tags — 98 tag names over 59 distinct
commits (25 in ZARC, 23 in ZARC Studio, 11 in OAIF) — carried work that was **not**
reachable from any branch. The deletion pass was reported to have unpinned them; that
report does not hold on re-measurement at this revision: `gh api
repos/zarc-labs/ZARC/git/refs/tags --jq '.[].ref'` and `git ls-remote --tags origin`
return exactly 25 `archive/*` refs for ZARC, 23 for ZARC-Studio and 11 for OAIF — the
full census count per repository — so these tags were never removed from the remotes
and still pin their otherwise-unreachable commits there. Re-measured 25-of-25 ZARC
tagged commits fail `git merge-base --is-ancestor` against `origin/main`. They were
additionally re-anchored on 2026-12-18 as 59 `refs/rescue/*` pins in the maintainer's
local clones and as three bundles in `estate-recovery-2026-12-18/`, and all 98 census
targets were re-verified as reachable from a rescue ref. This remains an open exposure,
but a narrower one than previously recorded: the objects exist on the remotes **and**
on one machine; if the rescue tags are ever deleted, a `git gc --prune=now` in a clone
would discard any copy not covered by a rescue ref or bundle. The remedy is to publish
them as ordinary branches, which is deliberately **not** done here because it would
re-introduce non-`main`/`pre-main` refs into an estate the owner asked to keep pruned.
It is listed in section 6 as an owner decision.

## 4. What 1.0.0 is

The frozen engineering baseline at the revision that the consolidated verification
workflow certifies green on the default branch of each repository: the controlled 3.0.0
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

- **Publication is a separate act from this record.** At the revision this bullet is
  written at, no `1.0.0` tag, GitHub Release, wheel, installer, deployment package or
  binary exists for this repository. The release act — annotated tag, GitHub Release and
  the CI-built artifacts attached to it — is authorised separately and is recorded, with
  its measured tag object, peeled commit, release url, per-asset SHA-256 digests and
  verification run ids, in the dated addendum in section 9. Standalone wheel installation
  remains unsupported because the tools read controlled schemas and fixtures from a full
  checkout.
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
`gh api repos/zarc-labs/<repo>/branches/main --jq .commit.sha`. Steps 1 to 4 below are the
sequence; section 9 states, with measured identities, which of them have been executed and
in which run. Steps 5 and 6 are owner decisions that stay open whatever the release act does.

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

## 8. Outcomes and corrections recorded the same day

### 8.1 What the retirement broke in CI, and how it was repaired

Deleting the tag namespace did not fail any version gate; it failed two surfaces that
resolved a tag name as a side effect of building or rendering. Both were found from a
failing job log rather than from a prediction, and both were repaired by removing the
tag dependency rather than by restoring a tag.

| Symptom | Root cause | Repair |
| --- | --- | --- |
| ZARC `native-review / Full Python discovery on provisioned host` failed with `AttributeError: _StubSite object has no attribute 'tag_commit'` | Section 3 changed the portal footer from a `releases/tag/…` link to a `/commit/…` link, and the footer now reads `site.tag_commit`; the minimal stub in `tests/test_website_i18n.py` enumerated the fields the footer used *before* that change. The generator modules call this shell with a real site object, which does carry the field, so only the hand-written stub went stale — and that stub is the test suite's only caller of the page shell, which is why no other job caught it. | zarc-labs/ZARC#1477 added the field to the stub and added a positive and a negative assertion so the coupling is now guarded: the rendered footer must contain the recorded commit, and must contain no `releases/tag/` substring. Both cases were run against the change (drop the field → four errors; reintroduce a tag URL → two failures). |
| Studio `zarc-browser-cutover.yml` could not build the publication it verifies | The workflow pinned ZARC revisions older than the commit that stopped resolving tag names, so `git rev-parse` on a retired baseline exited non-zero on the runner. | zarc-labs/ZARC-Studio#775 retargeted `ZARC_COMMIT` to `77aa0ca2f41243135ca4e7127ebae7b8a11fcf60` and `ZARC_BASE` to `d17fce3d5d81123957d68b63d05fc99b0854ee1d`. The pair was selected by measurement, not by age: the requirements tree and the runtime tree are byte-identical between them, so the check verifies the same content it verified before, and the pin is now at a revision whose baseline resolution is commit-anchored. |
| The deployed Studio site linked a GitHub Release that returns 404 | `public-site/index.html` cited the `v0.3.0-candidate` release; deletion of a tag deletes its Release, so the link died with it. | zarc-labs/ZARC-Studio#777 cites `77bfac4ee7658e85426a9f62a9c225fc1ad2ef37` as an immutable commit and states the retirement in the surrounding sentence. The published page still needs the re-run in 8.4 to reflect it. |

### 8.2 A finding in this document that was wrong when written

Section 1 first described the ZARC derivation as "resolves package metadata, falling back
to the same `pyproject.toml` line". That was accurate for the code as it stood minutes
after the version sweep and inaccurate afterwards: installed metadata was the primary
source, which lets stale local distribution metadata outrank the declared authority.
zarc-labs/ZARC#1476 reversed the precedence and pinned the negative cases described there.
The document was corrected against the merged code rather than the reverse.

### 8.3 A measurement asserted from a register rather than from a command

The Studio cross-repository pin was reported during this programme as lagging `main` by
122 commits against a tolerance of 50, and that number was repeated in a commit message
and a pull-request body as the reason the pin had to move. It was wrong. Measured on 2026-12-18 with
`git rev-list --count <pin>..origin/main` in a Studio clone: the previous pin
`05cb1132` lagged by 14 and the replacement pin `1686bafd21b07e3edcddbb14a9b3d95a9b068353`
lags by 4, both inside `max_commits_behind_main: 50`, and every Studio leg of the
consolidated run was passing. The actual red was 8.1's `AttributeError`. The pin was still
advanced — to a revision whose consolidated run completed with success, which is what the
pin rule requires — but the justification for advancing it changed from "the lag is
intolerable" to "the current pin is not the certified tip". A count copied from an earlier
ledger is a claim; the tolerance is only evidence once the subtraction has been run.

### 8.4 State at the time of writing, and what is still open

Measured on 2026-12-18 after the merges above:

- Each repository's `main` and `pre-main` name the same commit, and the only remote
  branches in all three code repositories are `main` and `pre-main`.
- `git ls-remote --tags origin` returns nothing in ZARC, ZARC Studio and OAIF, and the
  Releases endpoint returns an empty list for each; there is therefore no tag and no
  published artifact for any version, including `1.0.0`.
- The product version resolves to `1.0.0` from each authority in section 1 at the
  corresponding remote tip.
- The org profile page carries the same non-claim framing (zarc-labs/.github#10).
- Verdicts, re-measured later the same day rather than left at the snapshot above: the
  Studio pilot for the tree carrying 8.1's site fix completed **with success** (run
  `50290725416` at `0a2a0cdb`), and that same run publishes the Studio information site —
  the live page now cites the retired candidate by commit, so the deployed Studio surface
  is no longer stale. Earlier Studio revisions `1686bafd` and `a0899915` also completed
  with success, and that success is the basis for the pin in 8.3. The ZARC consolidated run
  for the tree containing 8.1's repair had not concluded at the time of writing.
- OAIF was separately re-verified green at `dd02e12b`, and its status site — published only
  by manual dispatch, so it had been serving a 2026-12-14 build — was republished (run
  `50292505349`); its `status.json` now reports `target_version: 1.0.0` while the page body
  continues to name `0.1.0-candidate.1`, which is a dependency identity, not the product.
- Outstanding, in order: the ZARC portal re-run (dead tag links survive in the deployed
  pages until it runs — three distinct `releases/tag/requirements-v…` targets were measured
  on the live site, each returning 404), the owner authorisation to
  cut `1.0.0` and to open a GitHub Release, and the decisions listed in section 6.

### 8.5 The frozen requirement tree was amended on 2026-12-18, and the sentinel follows

`tests/studio_integration_gate.py` pins `BASELINE_TREE` to the tree of
`docs/requirements`. Measured with `git rev-parse <rev>:docs/requirements`:

| Revision | Requirement tree |
| --- | --- |
| `17c9dde3` (PR #1405, the adopted 382-row register) | `28377d144ee8b6de870078616f582d4309b20288` |
| `e32400eb^` | `28377d144ee8b6de870078616f582d4309b20288` |
| `e32400eb` | `c22373926f9c6e9afa54228bb331b5ab6a64287e` |
| `origin/main` `38927068` | `28377d144ee8b6de870078616f582d4309b20288` |
| `origin/pre-main` `3057002d` | `c22373926f9c6e9afa54228bb331b5ab6a64287e` |

So the sentinel was still correct for `main` and stale only for `pre-main`, which is
exactly the state the gate surfaced as `verify-studio-integration / regression`
failing in run `50363716935` with `ValueError: Frozen requirement tree differs` at
`tests/studio_integration_gate.py:28`. Nothing else in the repository references that
SHA (`grep -rn 28377d144ee8b6de870078616f582d4309b20288` returns this document,
`CHANGELOG.md`'s historical line for PR #1405, and the sentinel itself).

The amendment itself is `e32400eb`, and it is a truthfulness repair rather than a scope
change: `docs/requirements/approval.json` cited issue #345 as the active change
request authorising the 3.0.0 approval, while `gh api repos/zarc-labs/ZARC/issues/345`
reports `closed / completed / 2026-12-08T18:41:38Z`. The record now says plainly that
no active change request authorises it. `manifest.json`, `README.md`, the verifier's
expected value and the two digest ledgers that pin those bytes follow in the same
commit. The approval `status` stays `PENDING`, `selected_scope` and `signer` stay null,
the trust anchor still admits no key, and no change request was invented.

The sentinel therefore moves to the tree `e32400eb` actually produced, per the file's
own rule that "a register amendment re-pins this sentinel". This does not approve,
accept, freeze or sign anything: the gate exists to detect unrecorded drift in the
frozen baseline, and the drift here is recorded above with its measured before and
after identities. If a later commit touches `docs/requirements` without a dated
entry here, the gate must go red again.

### 8.6 Dated correction (2026-12-23) — the 8.5 table states the command for one path and the values for another

The 8.5 table is not deleted or rewritten; it stands above as what was recorded on
2026-12-18. Measured again at this revision, its values do not follow from the command it
names at line 262, `git rev-parse <rev>:docs/requirements`. They are the trees of the
versioned **subpath** `docs/requirements/5.0.0` instead. Re-measured both ways:

| Revision | Recorded in 8.5 | `:docs/requirements` | `:docs/requirements/5.0.0` |
| --- | --- | --- | --- |
| `17c9dde3` | `28377d144ee8b6de870078616f582d4309b20288` | `978558bf7678eb2d6150d92cf0a086d6ae9e211c` | `28377d144ee8b6de870078616f582d4309b20288` |
| `e32400eb^` | `28377d144ee8b6de870078616f582d4309b20288` | `978558bf7678eb2d6150d92cf0a086d6ae9e211c` | `28377d144ee8b6de870078616f582d4309b20288` |
| `e32400eb` | `c22373926f9c6e9afa54228bb331b5ab6a64287e` | `648c510ffc051475ab65f68ca7e586dc56d3a14e` | `c22373926f9c6e9afa54228bb331b5ab6a64287e` |
| `origin/main` `38927068` | `28377d144ee8b6de870078616f582d4309b20288` | `978558bf7678eb2d6150d92cf0a086d6ae9e211c` | `28377d144ee8b6de870078616f582d4309b20288` |
| `origin/pre-main` `3057002d` | `c22373926f9c6e9afa54228bb331b5ab6a64287e` | `648c510ffc051475ab65f68ca7e586dc56d3a14e` | `c22373926f9c6e9afa54228bb331b5ab6a64287e` |

The specific false claim is the row at line 268: `e32400eb` did not produce the requirement
tree `c22373926f9c6e9afa54228bb331b5ab6a64287e` at the path the gate compares. The measured
value of `git rev-parse e32400eb:docs/requirements` is
`648c510ffc051475ab65f68ca7e586dc56d3a14e`, which holds exactly one entry — the `5.0.0`
subdirectory, whose tree is `c2237392…`. So `c2237392…` was a real tree, one level deeper.

The cause is a path move, not a rewritten commit. A commit's tree is content-addressed, so
`e32400eb` can never have had a different `docs/requirements` tree than the one measured
above; a "measured before the amend" reading is not available. The table was true of the path
the gate compared when it was written: `git show e32400eb:tests/studio_integration_gate.py`
has the sentinel `28377d14…` at line 12 and the comparison at line 27 against
`HEAD:docs/requirements/5.0.0`. Two later commits then broke that alignment in sequence —
`7c0855eb0` re-pinned the sentinel to `c2237392…` while `docs/requirements/5.0.0` was still
the compared path (correct at that revision), and `167d1a437` moved the compared path to
`docs/requirements` without re-measuring the value. The last two lines of 8.5 and this
section agree on one point: a change to `docs/requirements` needs a dated entry here, and
this is it.

### 8.7 Dated entry (2026-12-23) — the frozen requirement tree sentinel is re-pinned to `b84e0edc…`

`tests/studio_integration_gate.py` is red on `main`, `pre-main` and
`fix/baseline-tree-sentinel` alike with `ValueError: Frozen requirement tree differs`,
because the value it pins predates the path move it now measures.

- The register amendment is `167d1a437` ("Unify the version identity on a single source and
  de-version controlled paths"). It relocated the register from
  `docs/requirements/5.0.0/` to `docs/requirements/` and, in the same step, renamed
  `mapping-1.0.0-to-5.0.0.csv` to `requirement-id-mapping.csv`.
- Old pin: `c22373926f9c6e9afa54228bb331b5ab6a64287e`. New pin:
  `b84e0edcb33d91bb3d48cfcdd5862d2f87e110ca`, measured as
  `git rev-parse HEAD:docs/requirements` at base revision `adca786cf05caa7c21e5964716d283f0d057fc3b`.
- The old value is orphaned for this path: enumerating every commit that has ever touched the
  path (`git log --all --full-history --format=%H -- docs/requirements`, 26 commits) and
  resolving each one's `docs/requirements` tree yields
  `b84e0edc`, `648c510f`, `978558bf`, `09255c5b`, `40c99b30`, `3a3702b5` and `2789a0cb` — and
  never `c2237392…`. The object still exists in the store as a `tree` (it is a subpath tree,
  per 8.6), but no reachable commit pins it at the compared path.

What this re-pin does **not** claim: it approves nothing, accepts nothing, signs nothing and
freezes nothing. It does not turn an unapproved baseline into an approved one, and it records
no reviewer, approver or review date. `docs/requirements/approval.json` is not touched by this
change; it still reads `status: PENDING`, `signer: null`, and the change-request field still
says approval is blocked on owner action. Nothing was pushed, tagged, opened as a pull request
or published as a Release. The sentinel's own file describes it as a "Fail-closed source
baseline and regression evidence gate (not formal acceptance)" and writes
`formal_acceptance: "NOT RUN"` into every report it emits.

Verification status, stated honestly: what was checked locally is the tree-equality predicate
only — that `git rev-parse HEAD:docs/requirements` equals the new pin, and that the gate still
raises `Frozen requirement tree differs` against a deliberately wrong value, so the control has
not been made inert. The gate's three regression suites were not taken to a verdict here as the
basis for this re-pin; **CI, not this local run, is the authority for the
`verify-studio-integration / regression` legs.** A local run of this gate additionally requires
a clean tracked tree and an absent evidence directory, and its `native_execution` and
`desktop_browser_execution` fields assert nothing on any host. If a later commit touches
`docs/requirements` without a dated entry in this section, the gate must go red again.

## 9. Dated addendum - the publication act, 2026-12-18

Provenance: `DELEGATED_AGENT_RELEASE_ACT_2026-12-18`. The owner authorised the act on
2026-12-18 with "Drisya, code owner, is approving everything and continue and do all the
needfull to prepare for release 1.0.0" and directed its unsigned form with "publish the
release unsigned with signing marked NOT RUN". That is a delegated owner decision recorded
by the agent estate. It is not a code review, not an independent assessment, and not a
product acceptance. No reviewer, no review date and no approval disposition is asserted
here, and none was added to any register.

### 9.1 The certified revision and the promotion

| Item | Measured value |
| --- | --- |
| Revision tagged | `30db685b5337e01063f9bcd12db84e5e2d01eb66` |
| Route to it | merged PRs onto `pre-main`, then `main` fast-forwarded to the same commit |
| `compare/main...pre-main` before the promotion | `ahead=139 behind=0 status=ahead`, so the promotion is lossless |
| Promotion mechanism | server-side `PATCH git/refs/heads/main` with `force=false`, then `git ls-remote --heads` re-read |
| Consolidated verdict for the tagged commit | run `50404401190` - **success**, 93 jobs, every job `success`, including `Required consolidated verification verdict` (completed 2026-12-18T23:48:10Z) |
| Verdict on the `main` push of the same commit | run `50413326666` - **dispatched**, not yet concluded at the time of writing |
| Cross-repository pin at the act | `.github/zarc-studio-pin.json` `studio_commit ff791807d560bf997780f740a1fa5927b6fa16d4`, lag 14 against tolerance 50, ancestor of Studio `main 539d1196a5d22b25d22a75361821060807714752` |

Two measurements carry different weights and are kept apart deliberately. The tag rests on
run `50404401190`, which concluded **success** at exactly this commit, so the published
identity is backed by a completed measurement and not by a pending one. Run `50413326666`
is the same revision certified on the default branch; it is named as dispatched here and
its outcome is reported separately once it concludes.

### 9.2 The tag

| Item | Measured value |
| --- | --- |
| Name | `v1.0.0` |
| Tag object (annotated) | `f71a559f178c2609c7400c80824e4b560c476496` |
| `v1.0.0^{commit}` | `30db685b5337e01063f9bcd12db84e5e2d01eb66` |
| Signature | **NOT RUN** - annotated and unsigned; `git tag -v v1.0.0` reports `error: no signature found` |
| Tagger | `ZARC Labs Agent <52220055+NewtonRedRing@users.noreply.github.com>`, set with `GIT_COMMITTER_NAME`/`GIT_COMMITTER_EMAIL` so the tag names the acting agent rather than the host's human identity |
| Message provenance | `DELEGATED_AGENT_RELEASE_ACT_2026-12-18`, with the non-claim list and the `NOT RUN` signing statement in the tag body |
| Remote read-back | `git ls-remote --tags origin` returns `f71a559f… refs/tags/v1.0.0` and `30db685b… refs/tags/v1.0.0^{}` |

No commit was authored between certification and tagging: the tag names the certified commit
itself, and a correction to this act will add a new tag rather than move this one.

### 9.3 The GitHub Release and its assets

Release id `488611360`, url <https://github.com/zarc-labs/ZARC/releases/tag/v1.0.0>,
`draft: false`, `prerelease: false`, target `30db685b…`. The notes restate section 4 and
section 5 rather than introducing a new claim, and every byte attached was produced by run
`50404401190` on this revision - nothing was built on a workstation and nothing was rebuilt
for publication.

| Asset | Bytes | SHA-256 |
| --- | --- | --- |
| `zarc_engineering-1.0.0-py3-none-any.whl` | 1384790 | `7d8f1401f86c0514ff3ec8be45bc7da3ec69bc076d3ac9b1ca797576539387c9` |
| `zarc_engineering-1.0.0.tar.gz` | 1485909 | `e305572e52ab938d6738c0d3afe38ea0a6d13ce906dcb6397716f9e4c39dd638` |
| `certified-distribution.zip` | 5650588 | `8c1c0a2f30c2723e74363a95fa7b30af7b2f81931af562ccb64e34e18d608dd0` |
| `dependency-sbom.zip` | 29934 | `d05a38a4c12f2dc307e823c6569995820bf6be8ccd45527153765feccb1d41ee` |
| `portable-sdk-release-ubuntu-24.04.zip` | 4809 | `980c29ab1424124f7fcfc5c6f552538f7aff7429f8864dcfe9aa9a8a95237eff` |
| `portable-sdk-release-windows-2025.zip` | 4587 | `77faa159fe9c667470b29d57e2d8545423490acbf052cd8d99f6fda444c89c5d` |
| `BUILD_SHA` | 41 | `797097e39fd7e53ebf84330db2623b4e78d8e7b3043c2e28fa9985e537b8de39` |
| `RELEASE-SHA256SUMS.txt` | 589 | `ea320e403bedabac780b816c8d0477d50f2b86ce81f3f0bcd8a343bf5e39ec62` |

The loose wheel and source distribution match the digests that run `50404401190` recorded in
`provenance/build-provenance.json` byte for byte, and each `portable-sdk-release-*` bundle
carries a `revision.txt` naming `30db685b…`.

**Reproducibility, as measured rather than as assumed.** The wheel is byte-identical across
the two independent builds of this revision, which is exactly the comparison CI performs in
`Compare the repeated build byte for byte`. The two source distributions are **not**
byte-identical (`e305572e…` at 1485909 bytes against `59d28845…` at 1485961 bytes), because a
tar member records the filesystem mtime of the file it was packed from, which is the checkout
time and not a property of the revision; `ReproducibleArtifactTests` compares the sdist on
content instead. Both digests are published unchanged rather than reconciled into one.

**Artifacts remain unauthenticated.** `provenance/signature-status.json` in the attached
bundle states `signed: false` with the reason that the build job generates an ephemeral SSH
key and discards it, so `provenance/SHA256SUMS.sig` attests to nothing a consumer can pin.
`build-provenance.json` states `publication.published: false, registry: null`: nothing was
uploaded to a package index or an image registry. Signing is therefore recorded as
`NOT RUN`, not as `NOT_REQUIRED`, and the workspace signing material remains flagged,
uncommitted and untouched pending an owner disposition.

### 9.4 What this addendum supersedes in this record

- Section 5's first bullet says that at the revision it is written at, no `1.0.0` tag, GitHub
  Release, wheel, installer, deployment package or binary exists. That was the measured state
  when it was authored and it is retained as authored; from `f71a559f…` onward a tag, a
  Release and CI-built wheel and sdist do exist, and 9.2 and 9.3 are their identities. Every
  other non-claim in section 5 is unaffected and still holds.
- Section 8.4 records that `git ls-remote --tags origin` returns nothing in all three code
  repositories and that the Releases endpoint is empty for each. Re-measured on 2026-12-18:
  ZARC-Studio carries `v1.0.0` (tag object `cd41a66e719867bf0ab287bfec2d82cb34292615`, commit
  `ff791807d560bf997780f740a1fa5927b6fa16d4`, release `488400521`, 8 assets), OAIF carries
  `v1.0.0` (tag object `3ddcf0054d429db7dd034725ee8e94c7d607147b`, commit
  `234a1cda7b0d42c626701588124e78bac6c4bc66`, release `488208468`, 7 assets), and ZARC now
  carries the tag in 9.2. `archive/*` rescue refs remain in place; the non-`archive` tags are
  exactly one `v1.0.0` per repository.
- Section 6 steps 1 to 4 are executed by this addendum. Step 2 was verified rather than
  assumed: the Studio pin was measured as an ancestor of Studio `main` at lag 14 inside the
  declared tolerance of 50, so no pin refresh was needed for this act. Steps 5 and 6 - the
  disposition of the 98 rescue-pinned unreachable commits, and whether the `integration`
  layer declaration and the requirements baseline freeze proceed - remain owner decisions and
  are not answered here.

### 9.5 What the act still does not claim

Publication changes nothing about assurance. Product acceptance remains `NOT RUN` and
conformance remains `C0`. There is no independent review and no reviewer disposition. No
conformity, certification or industry recognition is asserted, including ASPICE, ISO 26262,
ISO/SAE 21434 and SOTIF. Hardware remains unqualified; runtime evidence in this tree is
synthetic, fixture, simulated or host-reference only, and a skipped test is not a passed
test. Standalone wheel installation remains unsupported because the tools read controlled
schemas and fixtures from a full checkout. OAIF `normative_admission` remains `false` with
all eight admission decisions `NOT RECORDED`, production qualification stays
`NOT QUALIFIED / NOT AUTHORIZED FOR PRODUCTION RELEASE`, and the estate
`synchronized_release_group` stays `NOT_FORMED`. The requirements baseline is still
`PENDING` and unaccepted: `v1.0.0` names the `zarc-engineering` product version and does not
rename or re-version the `3.0.0` requirements revision, and it is not the retired
`requirements-v1.0.0` baseline, which remains cited by commit and tree only.

### 9.6 The revisions this tag does not name, and why

An earlier candidate for this release was `pre-main 824d7930`, proved by dispatch
`50382388449`. That run ended **cancelled**, so it certifies nothing, and the revision itself
was separately shown to be red: three inventories in `aggregate_verification.py` refused the
adopted advisory-review wrapper because nothing declared it. zarc-labs/ZARC#1507 classified the
wrapper (manual-only, exempt from the gate-wrapper loop, with the owner admission and its
residual risk recorded in §10 of
[ci-workflow-duplication-audit-2026-12-18.md](ci-workflow-duplication-audit-2026-12-18.md)),
and the tree tagged here carries that repair plus #1508, #1510 and #1509.

The revision before it, `8ba95df3`, was reached by a consolidated dispatch (`50390581454`) that
ended with six failed jobs out of ninety completed. Four causes were measured before that run was
cancelled as superseded:

| Job | First `##[error]` | Cause | Closed by |
| --- | --- | --- | --- |
| `native-review / Full Python discovery on provisioned host` | `test_published_map_equals_a_fresh_derivation` — `\| 125 \|` published vs `\| 126 \|` derived | the generated command map was not re-derived when the adopted workflow landed | #1508 |
| `smoke-test / smoke` | same assertion | same single cause | #1508 |
| `verify-studio-paired-native / studio-native` | `Pinned Studio revision ff791807… is not reachable from Studio main 48a9c8ad…` | the script measured an `actions/checkout` `fetch-depth: 1` tree, where the pinned commit carries a graft | #1509 |
| `verify-offline-review-gates / verify-cross-repo-duplication` | same rule, rendered as `2968 commits behind` | same graft: `rev-list --count` counted the shallow window, not the drift. A complete clone of the same two revisions gives **12** | #1509 |
| `verify-studio-journeys / synchronized / clock` | `ERROR: update failed for projects: acpica, hal_ethos_u` | `west update` fetch failure against upstream Zephyr repositories, at 21:35:42Z | #1512 |
| `verify-distribution-packaging / Build the local lab image and smoke-run its entrypoint` | `ERROR: update failed for project cmsis_6` at 553 s inside `docker/dockerfile:119` | same class, 21:31Z, different project | #1512 |

**A draft of this section stated the last row as an upstream flake that a rerun cleared. The
rerun disproved that, and the correction is recorded here rather than silently dropped.** The
single-workflow rerun `50394356475`, dispatched on `pre-main` at `6ea56cbc`, got *past* the image
build — `west update` succeeded, so the fetch failure did not reproduce under isolation — and then
failed at the following step, which had never executed before:

```
/home/runner/work/_temp/<uuid>.sh: line 12:
/lab/out/workspace-evidence/host-packages.tsv: No such file or directory
```

That is a defect in this repository, not in the network. The step handed its container a recipe as
a single-quoted `bash -c '...'` argument, and an apostrophe in a comment inside that argument
(`dpkg's`) closed it early: the container received `mkdir`, `cd`, the recorder and `ls`, and every
line after the apostrophe ran as **host** shell, where `/lab/out` is not a path. A second
apostrophe two lines later (`repo's`) reopened the quoting, so the block stayed quote-balanced
overall and a parity check on quote counts finds nothing — the fault is the host/container quote
boundary. Reproduced locally against a stubbed `docker`: the container is shown the truncated
payload and the host prints the same line-12 error. Fixed in #1511 by feeding the recipe on stdin
through a quoted heredoc, which no apostrophe can close, and by making the step fail when
`host-packages.tsv` is absent or thin, so the inventory that step exists to capture cannot go
missing without a red job.

`ea670def`'s predecessor `21a56f8d` was then certified by candidate `50394881456`, which ended
**`cancelled` with `Required consolidated verification verdict` = `failure`** after six failed
jobs: the lab-image step above (still unfixed at that revision) and five `west update` fetch
failures — `cmsis_6` in `verify-wp04-native-ecu / native-cases`, `percepio` in
`verify-renode / lab-peripherals`, `edtt` and `cmsis-dsp` in the two
`verify-renode-peripherals` legs, and `verify-vhl-target-boot / native` — four minutes apart on
four different projects, while `git ls-remote --heads
https://github.com/zephyrproject-rtos/<project> main` answers for each of them from the maintainer
machine in under a second and the manifest at `413b789de` already carries `repo-path: CMSIS_6`.
Six projects failing across two runs, with the project differing every time, is shared-fetch
throttling under a ninety-job fan-out rather than a broken manifest. #1512 moved the recipe into
one `.github/scripts/west-update.sh` with a capped retry (three passes, last failure always
printed, every caller's `verify-dependency-source.sh`, `git diff --quiet HEAD --`,
`west forall -c 'git diff --quiet HEAD --'` and `west manifest --freeze` assertions untouched),
and re-pointed the twelve workflow call sites and both Dockerfile steps at it.

`ea670def` — the merged result of #1507 through #1512 — was then dispatched as candidate `e`
(`50399050395`) and is **not** the revision this tag names. Of its 92 jobs, 89 concluded `success`
and exactly one concluded `failure`:

| Job | First `##[error]` | Cause | Closed by |
| --- | --- | --- | --- |
| `verify-simulator-readiness / vss` | `fatal: unable to access 'https://github.com/COVESA/vehicle_signal_specification.git/': SSL connection timeout`, exit 128 | a bare `git ls-remote`/`git clone` of an upstream repository, with no transport retry, inside a ten-minute job whose sibling `curl` calls carried `--retry 3` | #1513 |

Two legs (`verify-studio-recordings / synthetic-soak`, `verify-renode / p01-hpc`) were still
running when that run was cancelled as superseded; both then concluded `cancelled` and the job
`Required consolidated verification verdict` concluded `failure`, the run concluding `cancelled` at
22:50:37Z. Its failure was therefore measured, not assumed, and no fast-forward of `main` was
attempted on its strength. This is the same external-fetch class that #1512 absorbed for
`west update`: six red legs across runs `50390581454`, `50394881456` and `50399050395`, on six
different upstream projects, none of which was unreachable from the maintainer machine.

zarc-labs/ZARC#1513 closes the class rather than the instance. `.github/scripts/git-fetch.sh` now
carries every remaining CI fetch of an external repository — the pinned VSS catalog clone and its
two tag lookups, the pinned Buildroot and Renode source clones, the pinned Studio and OAIF trees
read by the inventory and native-browser legs, and the `git fetch` inside
`.github/scripts/verify-studio-pin.sh` — with a capped number of attempts and a per-attempt
`timeout` ceiling so a stalled socket cannot silently consume the job budget, and it passes
`git ls-remote --exit-code`'s exit 2 straight through because an absent ref is a result about the
upstream rather than a network fault. The `--unshallow` fetch stays bare on purpose: a refusal to
deepen a grafted tree is already reported as a lower-bound warning. Nothing was loosened — each
call site keeps its `verify-dependency-source.sh`, pinned `rev-parse HEAD` and ref-count
assertions, and the shared-provisioning test now fails if an unguarded external fetch returns to
`.github/workflows`, `.github/scripts` or the container build; it was proved to fail against the
pre-fix workflow file and to pass against the fixed one.

The tagged revision `30db685b5337e01063f9bcd12db84e5e2d01eb66` is the merge of #1513 into
`pre-main`. It is certified by `50404401190`, `Consolidated main verification`, dispatched on the
dedicated ref `verify/main-candidate-2026-12-18f` at this exact revision: 93 jobs, all `success`,
verdict job `success`, run conclusion `success`. Two isolated re-measurements of the packaging
gate are recorded separately so the corrected lab-image step has its own measurement:
`50399211033` (`Verify distribution packaging`, dispatched on candidate `e`'s ref at `ea670def`)
concluded **success**, and `50404401190` re-measures the same gate at the tagged revision inside
its own consolidated fan-out.

### 9.7 How the attached bytes bind the revision

The digests in 9.3 are the platform's own; what follows is the independent confirmation of them, and two preparation-time readings that were wrong in ways a reader could repeat.

Two statements made during preparation are corrected here rather than dropped. First, the working draft of the tag message carried the
provenance token `DELEGATED_AGENT_RELEASE_2026-12-18`; the **published** tag object carries
`DELEGATED_AGENT_RELEASE_ACT_2026-12-18`, and the published value governs. Second, an
unfiltered `gh api git/refs/tags` listing truncated in a pipe was read earlier in this programme
as "no `v1.0.0` tag exists". That was a measurement failure, not a negative result: the
`archive/…` rescue refs flooded the page. A `ls-remote --tags` filtered to `refs/tags/v*` at the
same moment returns the tag above. A record that quotes a ref listing must show that the listing
was capable of printing the ref it denies.

The eight assets, as bound, measured from
`GET /repos/zarc-labs/ZARC/releases/488611360/assets` (`assets | length` = 8, every entry
`state: uploaded`). Each SHA-256 in 9.3 is the platform `digest` field for the uploaded bytes, and
each was recomputed independently from a fresh download of the same asset; all eight agree.
`BUILD_SHA` is the single line `30db685b5337e01063f9bcd12db84e5e2d01eb66`, so the attached bytes
name the revision, and `RELEASE-SHA256SUMS.txt` carries digests over six of the eight entries
(all of them except itself and `BUILD_SHA`).

The run produced 63 artifacts; the release attaches the six named above plus the two distribution
files and the two identity files. `container-image-evidence` (numbered `17274242475` among the
run's 63 uploads, 507,946
bytes) is deliberately not attached — the container step is host-reference evidence, not a
distribution item, and §5 says so. The attached distribution files are not a separate build:
inside `certified-distribution.zip` (10 members) `provenance/SHA256SUMS` names
`build/dist/zarc_engineering-1.0.0-py3-none-any.whl` = `7d8f1401…` and
`build/dist/zarc_engineering-1.0.0.tar.gz` = `e305572e…`, which are exactly the digests of the
attached `zarc_engineering-1.0.0-py3-none-any.whl` and `zarc_engineering-1.0.0.tar.gz`, so the
release binds that bundle from the inside rather than beside it.

### 9.8 Review state of the tree this act tagged

The every-file review register shipped at this revision
(`docs/governance/audit-snapshots/2026-12-18-exact-revision-review-register.json`, `source_commit
abba6cd959e1761ce8340cbf1f001eb3377af99e`) reports `approval: PENDING`,
`semantic_review_complete: false`, `metadata_only: 2691` and `content_accessed: 4` across its 2695
rows; it omits its own path by design, which is why `review-register --check` reads 2695 rows
against the 2696 paths the tag commit tracks and still returns zero findings. The release act
changes none of that: a tag and a release page are not a review.

### 9.9 Deployed surfaces after the act

- ZARC engineering portal: `Publish verified engineering portal` run `50413795195`, event
  `workflow_dispatch` on `main` at 23:53:11Z, concluded **success** at 23:56:45Z. Section 8.4
  recorded three distinct `releases/tag/requirements-v…` targets on the deployed pages, each 404.
  Re-read after that publish: `https://zarc-labs.github.io/ZARC/` (40,949 bytes) and the two
  internal HTML pages it links (`engineering-studio.html`, `de/index.html`) contain no
  `releases/tag/…` occurrence at all, only `https://github.com/zarc-labs/ZARC/releases`, which
  resolves. The dead tag links are therefore gone from the pages sampled, and the crawl is stated
  rather than implied: three pages, every internal non-asset link in the index.
- Studio information site: published inside the Studio consolidated pilot, which is green at
  `539d1196a5d22b25d22a75361821060807714752` (run `50396034255`).
- OAIF status site: `https://zarc-labs.github.io/OAIF/` still serves, and `status.json` reads back
  the anchor refreshed by OAIF PR #206. But the publisher is gone from that repository's default
  branch: `compare b3d62678...8af4edc2` lists `.github/workflows/publish-status-site.yml` among the
  files **removed** by OAIF PR #203, and the tree at `8af4edc2aaf531e87776a5a41fa8abbafacbea2f`
  carries `.github/workflows/verify.yml` alone. The page is therefore static-until-republished from
  this revision onward, which is an OAIF decision to make, not a ZARC claim to assert. The same
  removal took this estate's shared advisory caller with it, recorded in zarc-labs/.github#11.

### 9.10 How to re-measure this act

```bash
git ls-remote --heads origin main pre-main
git ls-remote --tags origin | grep -v 'refs/tags/archive/'
gh api repos/zarc-labs/ZARC/git/ref/tags/v1.0.0 --jq '"\(.object.type) \(.object.sha)"'
gh api repos/zarc-labs/ZARC/releases --jq '.[] | {id, tag_name, draft, prerelease,
  assets: [.assets[] | {name, size, digest}]}'
gh api repos/zarc-labs/ZARC/actions/runs/50404401190 --jq '{status, conclusion, head_sha}'
```

## 10. Dated correction - 2026-12-19: two claims in this record that were false when written

This section follows the idiom of §8.2 and §9.4: the correction is appended with its
measurement rather than silently folded into the prose above, so the earlier text stays
auditable as what it said.

### 10.1 The OAIF row of the §1 table named three artifacts that do not exist

§1 asserted, for the OAIF repository, an authority site `project(OAIFReview VERSION …)`
in `CMakeLists.txt`, a derivation through `cmake/OAIFReviewConfig.cmake.in` by
`@OAIFReview_VERSION@` substitution, and a validating test `test_single_product_version_authority`
in `tests/test_semantic_release_scope.py`. All three cells were fictitious. Measured:

- `CMakeLists.txt` is absent from zarc-labs/OAIF: the contents API returns 404 at the pinned
  immutable candidate revision `932cdee7d47ff94adbf844ca27daca90bb932a30`, and again at the
  `main` tip measured on 2026-12-19. OAIF's root listing at that revision carries no `cmake/`
  tree and no CMake build at all, so the row described a build system the repository does not
  have. The `main` tip is named by date rather than by token: it moves, and a moving reference
  inside a durable record is the staleness this section retracts.
- `tests/test_semantic_release_scope.py` exists nowhere in the estate. A workspace-wide
  `find` for the filename returned nothing, and `git ls-tree -r --name-only main` in ZARC
  matched zero paths containing `semantic_release`. The only two references to it anywhere
  were this row and a to-do row in `docs/governance/master-task-register.csv` naming the
  file at a recorded blob, i.e. the file was planned and never written, and the table then
  cited it as though it were load-bearing.
- The validating test named in the row therefore validated nothing. A reader relying on §1
  would have believed OAIF's product version was fail-closed by a gate that does not exist.

The row has been replaced with what OAIF actually declares, re-measured at its `main` tip:
the authority is `__version__` in `oaif/__init__.py` (`"2.0.0"`), the single declared source;
it derives `governance/release-gates.json` `candidate_version` (`"2.0.0"`), every declared
`format` constant and every `profile_version` constraint in `schemas/`; and
`tests/test_version_authority.py` is the gate that fails closed on drift. That test asserts
the authority is declared exactly once, matches a bare `X.Y.Z` with no prerelease suffix,
and agrees with the release-gate record and the schema-ID major segment.

The ZARC and Studio rows of the same table were re-measured at the same time and are
accurate: `tests/test_release_version_consistency.py` exists in ZARC, and
`tests/product-version-authority.test.mjs` exists in ZARC-Studio, against `pyproject.toml`
`version = "1.0.0"` and `package.json` `"version": "1.0.0"` respectively. Only the OAIF row
was wrong.

### 10.2 The §2 PRODUCT row is date-scoped and is now superseded by OAIF's own cutover

§2 lists `OAIF interface library 1.0.0` among the PRODUCT namespace examples and states it
was "Collapsed to `1.0.0` everywhere, from one authority each". That was true of the
2026-12-18 act and is no longer true of the estate: OAIF now declares `2.0.0`, and its
`candidates/0.1.0-candidate.1` tree was retired by the 2.0.0 clean sheet. The row is left
unchanged because it records a dated namespace decision, not a current currency claim; this
subsection is the note that a reader must not carry it forward. §2's own rule - a sweep that
renumbers a non-product namespace falsifies evidence - is unaffected, and nothing here
re-versions any ZARC or Studio namespace.

### 10.3 `README.md` contradicted §9 of this record

§9 documents the publication act: the tag, the Release, its assets and the certified
revision. `README.md` nonetheless still said that publishing the release "is a separate
authorised step that has not been executed, so no installer or wheel is offered here". Both
halves were false, re-measured on the remote:

- tag `v1.0.0`, annotated, object `f71a559f178c2609c7400c80824e4b560c476496`, peeled to the
  commit `30db685b5337e01063f9bcd12db84e5e2d01eb66`;
- GitHub Release `v1.0.0`, `draft=false`, `prerelease=false`, published
  `2026-12-18T23:51:49Z`, titled "ZARC 1.0.0 — unsigned engineering candidate", carrying
  eight assets: `BUILD_SHA`, `certified-distribution.zip`, `dependency-sbom.zip`,
  `portable-sdk-release-ubuntu-24.04.zip`, `portable-sdk-release-windows-2025.zip`,
  `RELEASE-SHA256SUMS.txt`, `zarc_engineering-1.0.0-py3-none-any.whl` and
  `zarc_engineering-1.0.0.tar.gz`.

A wheel and an sdist were therefore published, so "no installer or wheel is offered here"
was wrong on its face. The README bullet has been rewritten to state the publication as
measured. It still claims nothing the Release does not claim: the Release records itself as
`DELEGATED_AGENT_RELEASE_ACT_2026-12-18`, authorised by the repository owner and executed by
a delegated agent, and is not a code review, an independent assessment or a product
acceptance. No reviewer, review date or approval disposition is added by this correction.

### 10.4 What was deliberately NOT corrected

`docs/oaif-review-pin.json` still names `candidate_commit` `9040bd3f0000dbefe908f42ac562205a54b2f9c0`
and `candidate_version` `0.1.0-candidate.1`, and its `superseding_records` block says the
reconciliation of the two 2.0.0 pin records "is NOT done and NOT claimed here". That file was
left byte-unchanged, for a recorded reason rather than an oversight:

- `docs/governance/oaif-2.0.0-stale-reference-inventory-2026-12-19.json` dispositions it
  `PRESERVE_AUTHORIZED_PATH` at row SR-06 and states that editing the pin "IS the cutover
  decision, which `release-gates.json` records as NOT_AUTHORIZED".
- `docs/governance/oaif-200-candidate-migration-register-2026-12-19.json` lists
  "editing `docs/oaif-review-pin.json` to the candidate revision" among the rejected actions,
  because a single shared pin would silently re-endorse every dated record that cites it.

The reconciliation the file defers is in fact already done and recorded, just not in that
file: the stale-reference inventory measures that both 2.0.0 pin records have been tracked in
the same tree since `2026-12-19T08:26:01Z` (PR #1535, merge commit `fe96f42c3701d86b746676314c23528e222c66f7`),
that neither file names the other, and that they have disjoint readers -
`docs/oaif-2.0.0-candidate-pin.json` is read by `oaif_candidate/pin.py`, `checkout.py`,
`oaif_vendor.py`, `check_terminology.py` and its two suites, while
`docs/governance/oaif-2-0-0-candidate-pin.json` is read by `oaif_consumer/consumer.py`,
`pin_resolution.py`, `oaif2/authority.py`, `oaif_revision_authority.py` and
`tests/test_oaif2_canonical_core.py`. They carry different schemas
(`oaif.consumer-review-pin/2` `FROZEN_REVIEW_CANDIDATE` against `zarc.oaif-candidate-pin/1`
`CANDIDATE_NOT_AUTHORIZED`). They are therefore not duplicates and must not be deduplicated.
Writing a pointer into the preserved file would duplicate a correction that already exists in
a gated record, at the cost of falsifying its byte-identity disposition.

PR #1535's head also moved after the pin file recorded it: the file names
`67af0dfcd36f42891fe82b96f5744a49c1b06b01`, while the merged PR's head is
`5e07b65d04a5d4b7ebd2dc90600466a9cea3132d`. The field is explicitly
`state_at_measurement`, so the recorded value was accurate at the instant it was taken and is
left as the dated sibling it is.

### 10.5 How to re-measure this correction

```bash
git -C ../OAIF rev-parse main
gh api repos/zarc-labs/OAIF/contents/CMakeLists.txt --jq .sha          # expect 404
gh api repos/zarc-labs/OAIF/contents/oaif/__init__.py?ref=main --jq .content | base64 -d | grep __version__
gh api repos/zarc-labs/OAIF/contents/tests/test_version_authority.py?ref=main --jq .size
git ls-tree -r --name-only main | grep -c semantic_release              # expect 0
gh api repos/zarc-labs/ZARC/releases/tags/v1.0.0 --jq '{draft, prerelease, assets: [.assets[].name]}'
git ls-remote --tags origin | grep 'v1.0.0'
gh api repos/zarc-labs/ZARC/pulls/1535 --jq '{merged, merged_at, head: .head.sha}'
```

## 11. Dated correction — 2026-12-25: three statements about the release surface that the published bytes do not carry

Same idiom as §10: the earlier prose stays as written and the measurement is appended. All three
were re-measured against the **published** v1.0.0 assets, not against a local build; nothing here
retags, re-attaches, re-cuts or signs. The machine-readable companion record is
`docs/governance/release-identity-2026-12-25.json`, gated by
`tests/test_release_version_consistency.py::PublishedReleaseIdentityTests`.

### 11.1 The Release body's reproducibility sentence is unqualified in a way §9.3 is not (PRD-056)

The published Release body states "Every asset is a byte-for-byte copy of an artifact produced by
the certified run above." Read strictly that is about provenance — each attached file was produced
by run `50404401190` — and it is true. Read as a reproducibility claim it is false, and readers do
read it that way, because the certified run built twice and the two source distributions differ.
Re-measured from the attached `certified-distribution.zip`
(`sha256 8c1c0a2f30c2723e74363a95fa7b30af7b2f81931af562ccb64e34e18d608dd0`, downloaded, not built):
`provenance/build-provenance.json` records `source_date_epoch 1797633819` at
`revision 30db685b5337e01063f9bcd12db84e5e2d01eb66` with the wheels identical at
`7d8f1401f86c0514ff3ec8be45bc7da3ec69bc076d3ac9b1ca797576539387c9` and the sdists not:
`zarc_engineering-1.0.0.tar.gz` is `e305572e52ab938d6738c0d3afe38ea0a6d13ce906dcb6397716f9e4c39dd638`
at 1,485,909 bytes in the certified tree and
`59d28845d3362d838aa2c22e429da8d75c812da98cc7811c5157a18d76fd01de` at 1,485,961 bytes in the repeat
tree — a 52-byte difference at a pinned epoch.

§9.3 already states the cause: a tar member records the filesystem mtime of the file it was packed
from, which is the checkout time and not a property of the revision. The correction is therefore not
"no surface says it" — this record and the workflow's own comment above the `cmp` step both say it —
it is that the **published body** says the opposite sentence without the qualifier. Editing that body
is a release action on an owner-held object, so the sentence an owner should publish is recorded here
rather than applied here: *the wheel is byte-reproducible across the two certified builds; the source
distribution is not, because tar members carry checkout mtimes, and the gate compares the sdist on
content (`ReproducibleArtifactTests`) rather than by digest equality.* The CI job that would produce
the evidence is `verify-distribution-packaging.yml`, step
"Compare the repeated build byte for byte" (`cmp` over the wheel, digest pair recorded for both
artifacts), followed by `tests/test_distribution_packaging.py`; no build was run in this lane, per
the standing instruction to let GitHub Actions do the building.

### 11.2 §9.7's "the release binds that bundle from the inside" is true of the digests and false of the paths (PRD-055)

§9.7 reads the shipped `provenance/SHA256SUMS` and notes that its `7d8f1401…` and `e305572e…`
values equal the digests of the attached wheel and sdist. That holds. What §9.7 does not say, and
what a consumer discovers immediately, is that none of its eight entries resolves from the extraction
root: the archive stores its members at `dist/`, `dist-repeat/`, `provenance/` and two root files,
while the manifest names all eight with a `build/` prefix, and four of those names
(`build/sbom/native-workspace-sbom.cdx.json`, `build/sbom/python-environment-sbom.cdx.json`,
`build/sbom/sbom-scope.json`, `build/sbom/west-checkouts.tsv`) ship nowhere in this artifact at all.
Measured with `unzip -l` and `unzip -p … provenance/SHA256SUMS` on the downloaded asset: 10 members,
8 manifest entries, 0 entries verifiable, `sha256sum -c provenance/SHA256SUMS` after extraction
reports 8 unreadable files. So the flagship asset's own integrity record is unusable as published,
and the sentence "the release binds that bundle from the inside" must be read as binding the *digest
values*, not as a check a consumer can run.

The generator is corrected in-tree at `5bb8aab0c`: the "Record and verify the artifact digest
manifest" step of `.github/workflows/verify-distribution-packaging.yml` now writes
`build/provenance/SHA256SUMS` naming only the members that ship inside the artifact, relative to
that artifact's extraction root, plus `SHA256SUMS.workspace` for workspace-root coverage including
the sbom tree; the `artifact-provenance` job then fetches the assembled artifact with
`actions/download-artifact` and runs `sha256sum --check --status provenance/SHA256SUMS` from the
extraction root, requiring a one-byte-corrupted and a removed member to both fail. That is the
post-build check this finding asked for, and it is a CI leg: this lane ran no build, so the job's
green state is asserted by its definition and by run records, not by local execution. The attached
v1.0.0 asset predates the correction and will keep failing its own manifest until an owner re-cuts
it; consumers must not read that failure as tampering.

### 11.3 The published digest manifest covers six of eight assets and BUILD_SHA is not one of them (PRD-177)

§9.7 says `RELEASE-SHA256SUMS.txt` "carries digests over six of the eight entries (all of them
except itself and `BUILD_SHA`)" — accurate, and the reason the Release body's shorter phrase
"digests over the assets above" must not be reused: it implies the revision anchor is checkable and
it is not. Re-measured: the attached manifest is 589 bytes / 6 lines and names
`certified-distribution.zip`, `dependency-sbom.zip`, `portable-sdk-release-ubuntu-24.04.zip`,
`portable-sdk-release-windows-2025.zip`, `zarc_engineering-1.0.0-py3-none-any.whl`,
`zarc_engineering-1.0.0.tar.gz`. Each of those six equals the platform `digest` field of the same
asset (`gh api repos/zarc-labs/ZARC/releases/488611360/assets --jq '.[] | [.name,.digest] | @tsv'`),
so the six that are present are right; the two that are absent are `BUILD_SHA` — the only asset
tying the bytes to revision `30db685b…`, whose own platform digest is
`797097e39fd7e53ebf84330db2623b4e78d8e7b3043c2e28fa9985e537b8de39` and whose content is the single
line `30db685b5337e01063f9bcd12db84e5e2d01eb66` — and the manifest itself, which cannot digest
itself. No checksum was invented for either: the only new recorded values are the platform's own
`digest` fields, read over the API.

The rule recorded for any future cut, and the rule the companion record is gated against, is: **list
every release asset except the manifest itself, including `BUILD_SHA`, and state any exclusion inside
the manifest rather than only in the note.** Applying it to v1.0.0 means re-attaching
`RELEASE-SHA256SUMS.txt` (and, for 11.2, `certified-distribution.zip`) to the published Release, which
is an owner release decision; both are recorded as `OPEN_OWNER_DECISION` deviations.

### 11.4 How to re-measure this section

```bash
PYTHONPATH=src python -B -m unittest tests.test_release_version_consistency -k PublishedRelease
PYTHONPATH=src python -B -m engineering.tooling.verification.verify_release_identity --live
git ls-remote --tags origin 'refs/tags/v*'
gh api repos/zarc-labs/ZARC/releases/tags/v1.0.0 --jq '{id, tag_name, draft, prerelease,
  published_at, assets: [.assets[] | {name, size, digest}]}'
curl -sL -o RELEASE-SHA256SUMS.txt \
  https://github.com/zarc-labs/ZARC/releases/download/v1.0.0/RELEASE-SHA256SUMS.txt; wc -l RELEASE-SHA256SUMS.txt
curl -sL -o cd.zip https://github.com/zarc-labs/ZARC/releases/download/v1.0.0/certified-distribution.zip
unzip -l cd.zip; unzip -p cd.zip provenance/SHA256SUMS
( cd "$(mktemp -d)" && unzip -q /path/to/cd.zip && sha256sum -c provenance/SHA256SUMS )  # 8 unreadable
```

### 11.5 What this section deliberately does not do

It publishes nothing. No tag was created, moved or deleted; no Release object was edited, no asset
re-attached; nothing was signed and no signing material was provisioned; no artifact was built
locally. The digests recorded above are the platform's own `digest` fields and the digests of files
downloaded from the published asset URLs, so they authenticate the bytes against GitHub, not against
an independent signing identity — the shipped `provenance/signature-status.json` still states
`signed: false`, and this correction inherits that limitation.

