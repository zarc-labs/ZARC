# Delegated owner-decision record — 2026-12-18

Status: controlled governance record. This document records the owner decisions
taken under the 2026-12-18 delegation that stand between the estate and a
professional `1.0.0`, and the measurements that support each one. It does not
and cannot change any §30 baseline state: formal requirements signing remains
NOT RECORDED, `docs/requirements/approval.json` remains unsigned and
`PENDING` — untouched and byte-identical at blob
`20a49c68ca83fe283dad9046fb1c45024064bc6e` — independent human review remains
NOT RECORDED, product acceptance remains NOT RUN, conformance remains C0 and
the requirements freeze remains unrecorded. Only the underlying governance acts
(real signatures by an enrolled key, real independent review, real acceptance
executions) move those states, and none of them was performed by this
delegation. Companion machine-readable record:
`docs/governance/requirements-baseline-approval-2026-12-18.json`.

Every decider, reviewer and approver named here is a delegated-agent
provenance token (`DELEGATED_AGENT_OWNER_2026-12-18`). No human identity is
asserted as the authority for any decision in this document.

Structure and tone follow the previous anchor,
`docs/governance/delegated-decisions-2026-12-17.md`.

## 1. Delegation

On 2026-12-18 the project owner issued: "I am autherizing everything and you
can take recommneded decisions on behalf of me". That delegation is exercised
here for the five decisions below. Its limits are stated per decision: three of
the five required a code or configuration change outside the authorised write
set and are therefore recorded as decisions plus a hand-back (§8), not as
completed edits.

Authority basis inspected: the 2026-12-17 delegation record
(`docs/governance/delegated-decisions-2026-12-17.md`), the owner-direction
vocabulary in `docs/governance/formal-approval-mechanism-2026-12-12.json`, the
paired approval gate
(`src/engineering/tooling/governance/approval_vocabulary.py`), the controlled
verifier (`docs/verify_requirements.py`), and
`docs/architecture/baseline.json` `maintainer_approval`.

All counts and platform states in this document were re-measured on 2026-12-18
against base revision `963d1cf80fe28f87cd00ff32fe1966e0c8151839` (the `pre-main`
and `main` tip, which are identical) and against the live GitHub organisation.
Nothing here is evidenced by a queued or in-flight CI run: the gates cited were
executed locally to completion (§7, §9).

## 2. Requirements baseline 3.0.0 — normative authority for 1.0.0

**Decision (recorded).** The baseline
`requirements-v3.0.0-terminology-draft.1` is confirmed as the normative
requirements authority for the `1.0.0` release. The approval scope is exactly
the existing string — `Requirements-only terminology revision; product
acceptance NOT RUN.` — and `acceptance_evidence` remains `NOT RUN`. Product
acceptance is a different and larger act; it has not happened and this decision
implies nothing about it.

**Form of the record: successor record, not a mutation of `approval.json`.** The
delegation asked for `signer` and `approved_at` to be written into
`docs/requirements/approval.json` and for a provenance field to carry the
2026-12-18 authority. Measured against the code that parses that file, every one
of those three edits makes the controlled verifier fail rather than pass. The
decision is therefore recorded as an `OWNER_DIRECTION` act in
`docs/governance/requirements-baseline-approval-2026-12-18.json`, using the
decision class and status token the repository's own gate already defines and
already uses for a genuine owner direction that is not a formal signed approval
(the 2026-12-08 decision in `baseline.json` `maintainer_approval`). This is the
same distinction REQ-REV-000004 was written to preserve: one status word must not
mean both "the owner decided" and "the baseline is signed".

The blocking assertions, all read at base revision:

| Location | Assertion | Consequence for the requested edit |
| --- | --- | --- |
| `docs/verify_requirements.py:258` | `set(approval) == {"decision", "signature"}` | No top-level provenance key can be added |
| `docs/verify_requirements.py:269` | decision admits exactly ten keys: `baseline`, `change_request`, `approval_scope`, `manifest_sha256`, `artifact_sha256`, `acceptance_evidence`, `status`, `signer`, `approved_at`, `selected_scope` | **No field exists to carry delegation provenance.** The instruction "add/extend whatever field the schema allows" is unsatisfiable — the schema allows none. This corrects the delegation brief |
| `docs/verify_requirements.py:271-274` | while `status == "PENDING"`, `signature` and all of `signer`, `approved_at`, `selected_scope` must be null (failure message: "pending approval claims assent") | Writing `signer`/`approved_at` while leaving `PENDING` is an explicit verification failure |
| `docs/verify_requirements.py:276-306` | `APPROVED` needs an allowed-signers file for this baseline, a UTC second-precision timestamp, a non-empty `selected_scope`, and a `-----BEGIN SSH SIGNATURE-----` that passes `ssh-keygen -Y verify` | The signers file is absent (measured below) and lives in `.github/`, outside this write set; an agent cannot produce a verifying signature |
| `docs/verify_requirements.py:363` | register rows must read `DRAFT` while approval is `PENDING` and `BASELINED` once `APPROVED` | All 382 rows read `DRAFT` (measured); flipping status alone invalidates the register check and requires editing the hash-bound controlled CSV |
| `src/engineering/tooling/governance/approval_vocabulary.py:139` | `requirements_baseline.approval_decision` in `baseline.json` must equal the `approval.json` status | A one-sided edit produces a gate contradiction in `docs/architecture/baseline.json`, also outside this write set |
| `docs/governance/delegated-decisions-2026-12-17.md` §8 | "no agent-generated or agent-held signing key may be used for real approvals" | The delegation cannot manufacture the signature; a non-verifying signature is a red gate, not an approval |

Measured blocker detail: the verifier derives its signers path from the `BASELINE`
constant, i.e. `.github/allowed-signers/requirements-v3.0.0-terminology-draft.1`.
That file does **not** exist on 2026-12-18; the directory contains exactly one
file, `requirements-v3.0.0` (single line, `ssh-ed25519`, no `principal=` field).
The baseline-name mismatch means the `APPROVED` branch cannot verify even with a
key, until `.github/allowed-signers/` is populated at the derived path — work
belonging to the agent that owns `.github/` this hour (§8).

State after this decision, unchanged and verified: `approval.json` still reads
`signer: null`, `approved_at: null`, `status: PENDING`,
`acceptance_evidence: NOT RUN`, `signature: null`; `docs/verify_requirements.py`
exits 0 with `Approval: PENDING; acceptance: NOT RUN`.

**Correction to the delegation brief.** Issue #345 is **not** open. Measured
2026-12-18 with `gh issue view 345 --repo zarc-labs/ZARC --json
state,stateReason,closedAt`: `state: CLOSED`, `stateReason: COMPLETED`,
`closedAt: 2026-12-08T18:41:38Z`, title "Apply terminology standard to the
active requirements and every tracked file". It does not currently ask for this
approval; the 2026-12-17 record §2 already reconciled that citation as
historical, and the `change_request` URL field in the controlled record is a
neutral citation that this document leaves untouched.

## 3. `requirements_baseline.previous_tag_commit` is a commit citation

**Decision (confirmed).** `ceec6f61860ffd3cd5a6f7ee27c678ae7d284592` is the
authoritative citation for the previous requirements baseline and must be read
as a **commit**, never as a resolvable tag.

Measurements, all completed locally on 2026-12-18:

- `git cat-file -e ceec6f61860ffd3cd5a6f7ee27c678ae7d284592^{commit}` → succeeds;
  `git cat-file -t` → `commit`. The object exists and is reachable as a commit.
- The tag `requirements-v3.0.0` does not exist. `git rev-parse -q --verify
  refs/tags/requirements-v3.0.0` → empty. Remote tag refs for ZARC → 0.
- Published tags estate-wide → **0 in each of the four organisation
  repositories** (`ZARC`, `ZARC-Studio`, `OAIF`, `.github`), measured with
  `gh api repos/zarc-labs/<repo>/tags` (each returns `[]`) and
  `gh api repos/zarc-labs/<repo>/git/refs/tags` (each 404). The brief's
  "0 remote tags estate-wide" is confirmed.
- `SECURITY.md` was already repaired. Line 13 addresses the historical baseline
  by commit — ``requirements-v3.0.0`` at commit [`ceec6f61`](https://github.com/zarc-labs/ZARC/commit/ceec6f61860ffd3cd5a6f7ee27c678ae7d284592) — and states explicitly that "the
  pre-1.0.0 tag namespace was retired on 2026-12-18, so this name is an
  identifier and not a resolvable ref". `docs/verification/configuration-control.md`
  carries the same rule ("a historical baseline is cited by commit and tree,
  never by tag name"). No edit was needed in either file.

**Naming-vs-reality note (recorded, not renamed).** The single source
`docs/architecture/baseline.json` still calls the field a tag in its key
names. Measured `requirements_baseline` block: `tag: null`, `tag_commit: null`,
`previous_tag: "requirements-v3.0.0"`, `previous_tag_commit:
"ceec6f61860ffd3cd5a6f7ee27c678ae7d284592"`. So the only field carrying a real
value is named `previous_tag_*` while the values are a retired identifier and a
commit SHA. Renaming `previous_tag` / `previous_tag_commit` (or the `tag` /
`tag_commit` pair `baseline_approval.freeze()` writes at lines 189-190) is
deliberately **not** done here: `docs/architecture/` is outside this write set,
the file is hash-bound, and other agents and consumers read those keys this
hour. The mismatch is a naming debt item, handed back in §8. Until it is
renamed, the governing rule is the one already published in `SECURITY.md`:
`previous_tag` is an identifier, `previous_tag_commit` is the resolvable
citation.

## 4. The `integration` layer declaration — decision accepted, premise corrected

**Decision (recorded as owner direction).** `zarc-labs/.github` is the
organisation's **`integration`-layer** repository. Basis, verified 2026-12-18
against the live repository tree: it holds `profile/README.md` (the organisation
profile), org-wide community-health and policy files (`README.md`,
`SECURITY.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `LICENSE`,
`.github/ISSUE_TEMPLATE/*`, `.gitattributes`), and it is the only repository in
the organisation whose entire content exists to be consumed by other
repositories rather than to ship a product. Default branch `main`, created
2026-11-30, public, 33 KB.

**Premise correction — the cited implementation anchors do not exist at this
revision.** The delegation states that `src/engineering/repositories/estate.py:88-90`
reads a layer named `integration` out of a repository inventory, and that
`product_repositories.json` holds 7 repos over 3 layers. Neither is reproducible
at `963d1cf8`. Searches actually run, all negative:

| Searched | Method | Result |
| --- | --- | --- |
| `src/engineering/repositories/estate.py` | `git ls-files \| grep -i estate` | **absent**; no `estate.py` anywhere in the tree |
| `product_repositories.json` | `git ls-files \| grep -i product_repositor` | **absent**; no such file tracked |
| the literal key `integration` as a layer | `git grep -ln "\"integration\""` | 6 hits, none a repository inventory: `docs/architecture/package-layering.json`, `simulation/virtual-lab/models/model-scope.json`, `src/engineering/tooling/simulation/verify_model_scope.py`, `tests/platform/test_dependency_transition.py`, `tests/test_model_scope_gate.py`, `docs/governance/…` — all about package/model layers, not repositories |
| `inventoried_at` (the staleness field) | `git grep -ln "inventoried_at"` | **no hits anywhere** — the "3 days stale" figure is not reproducible from this repository |
| a `"layer"` key in any tracked JSON repo registry | regex census over `docs/governance/*.json` | no repository-layer vocabulary found |
| any ref that ever added those paths | `git log --all --diff-filter=A -- src/engineering/repositories/estate.py product_repositories.json` | **empty** — not on any local or fetched ref |

**What the cross-repo consistency surface actually is.** The real estate
inventory is the live GitHub organisation, measured at **4** repositories
(`ZARC`, `ZARC-Studio`, `OAIF`, `.github`) — not 7. The real machine-checked
cross-repo surface in ZARC is:

- `.github/workflows/verify-repository-inventory.yml` — "Paired repository
  structural inventory". It pins Studio via the single source
  `.github/zarc-studio-pin.json`, clones ZARC-Studio at `studio_commit`, runs
  `verify-studio-pin.sh`, generates two structural inventories, and byte-compares
  the paired publication files. It is a ZARC↔Studio **pair** gate; it has no
  notion of a layer and never enumerates the org's repositories.
- `src/engineering/tooling/verification/repository_inventory.py` — inventories a
  single tracked tree at an exact revision (syntax parse, link review, entry
  counts). No layer field, no repository registry.
- `tests/test_repository_inventory.py` — operates on a synthetic temp repo; it
  asserts nothing about GitHub org contents, so there is **no test that compares
  a declared inventory against the live org repo list**. The blast-radius
  question posed in the delegation cannot be answered against such a test
  because no such test exists.

**Blast radius as actually measured, for whoever implements the declaration.**
Adding `zarc-labs/.github` to any future repository inventory carries these
concrete risks, each verified today:

1. **It has no CI workflows at all.** Its tree contains no `.github/workflows/`
   directory. Any assertion of the form "every inventoried repository reports a
   consolidated verification verdict" or "every inventoried repository declares
   workflows" would **fail** for `.github`, not merely return no value. Note that
   `configuration-control.md` already documents this repo by its old name as
   having "pull-request-required protection with no required contexts because it
   declares no workflows" — that characteristic is real and is the hazard.
2. **It cannot satisfy the aggregate-verdict contract** that
   `required_status_checks.contexts == ["Required consolidated verification
   verdict"]` imposes on the other three, because no workflow in it can report
   that context. A declaration must therefore mark `.github` as exempt from
   verdict-bearing, or the gate goes red.
3. **There is no `inventoried_at` field to go stale** in ZARC today, so the
   staleness concern is untestable here. For currency, the measured `pushed_at`
   of `zarc-labs/.github` is `2026-12-18T11:57:21Z` — same-day, not 3 days stale.
4. **Issue premise on ZARC #1229**: the issue is `OPEN` (measured), titled
   "[P0][WP43-48] Verification, reproducible builds and coordinated release
   engineering". Its body does not name an `integration` layer or a repository
   inventory, so the "last substantive leg" attribution is not verifiable from
   the issue text at this revision.

**No code change was made.** `src/` is outside this write set, and in any case
the files named as the change targets are absent. §8 hands the implementation
back with the corrected surface.

## 5. The `1.0.0` tag and GitHub Release authority

**Decisions (recorded).**

1. **Tags are cut at post-fix green tips.** A `1.0.0` tag is created only on a
   revision whose consolidated verification verdict is green after the fixes
   recorded in this campaign land — not at an in-flight or pre-fix revision, and
   not at a tip whose verdict has not been read.
2. **Tags are annotated and never repointed once published.** This matches the
   intent of the (still disabled) `Immutable release and baseline tags` ruleset
   28480708, whose rules are `deletion`, `non_fast_forward`, `update` — measured
   `enforcement: disabled`, so immutability remains convention, not platform
   enforcement (§7 and `docs/verification/configuration-control.md`).
3. **Tagger identity comes from host git config — a known limitation, so the
   provenance token goes in the tag MESSAGE body.** Measured on the release
   host: `git config user.name` → `ZARC Labs Agent`, `git config user.email` →
   the owner's noreply address. The tag object's *identity* fields therefore
   carry host-configured values and prove nothing about authority. The durable
   statement of authority must be written into the tag message body as a
   `DELEGATED_AGENT_...` token, exactly as this record uses
   `DELEGATED_AGENT_OWNER_2026-12-18`. No human name is used as an approver token.
   The repository already runs this convention for commits: a census of the last
   200 `origin/main` commit messages finds 40 `Provenance:` trailers, dominant
   token `DELEGATED_AGENT_EXECUTED_2026-12-18` (18 exact plus 15 with a trailing
   period) over its 2026-12-17 equivalent — provenance lives in the message
   body, never in the identity fields. This record's commit carries that
   established trailer.
4. **The `1.0.0` version authority per repo is unchanged and was verified at
   each repository tip on 2026-12-18:**

| Repository | Single version authority | Measured value |
| --- | --- | --- |
| ZARC | `pyproject.toml` `[project] version` (line 7) | `1.0.0` |
| ZARC-Studio | `package.json` `version` | `1.0.0` (`name: zarc-studio`) |
| OAIF | `CMakeLists.txt` `project(OAIFReview VERSION ...)` (line 17) | `1.0.0` |

   Note for the release note: `docs/oaif-review-pin.json` still pins OAIF
   `9040bd3f0000dbefe908f42ac562205a54b2f9c0` at `candidate_version`
   `0.1.0-candidate.1` with `status: REVIEW_ONLY`, and
   `.github/zarc-studio-pin.json` pins Studio `1686bafd21b07e3edcddbb14a9b3d95a9b068353`,
   measured **11 commits behind** live Studio main `d48251453e1562b3ce1554f05a39bc44f81d0f02`
   against a tolerance of `max_commits_behind_main: 50` — within tolerance, so no
   drift gate trips today. Both pins must be re-pointed as part of the release
   step; that is `.github/` work (§8).

**Not decided here.** No tag was created, no GitHub Release published, and no
promotion of `pre-main` to `main` was performed. `origin/main` and
`origin/pre-main` are identical at `963d1cf8` (measured) and were left so.

**Dated correction (2026-12-18, later the same day).** The paragraph above is a point-in-time
measurement taken while `main` and `pre-main` were both at `963d1cf8`, and the release act
executed later that day supersedes it. Measured on the remote after the act: `pre-main` was
fast-forward-promoted to `main` at `30db685b5337e01063f9bcd12db84e5e2d01eb66` (server-side ref
update with `force=false`, no merge commit, so `pre-main` survived), the unsigned annotated tag
object `f71a559f178c2609c7400c80824e4b560c476496` names that commit, and GitHub Release
`488611360` — `draft: false`, `prerelease: false`, published 2026-12-18T23:51:49Z — carries 8
assets built by the certified run `50404401190` at that revision. The Studio pin statement above
is historical in the same way: #1499 moved `.github/zarc-studio-pin.json` from `1686bafd` to
`ff791807d560bf997780f740a1fa5927b6fa16d4`, which was Studio `main` at the act (lag 14 of
`max_commits_behind_main: 50` against Studio `main 539d1196`). The OAIF statement is not:
`docs/oaif-review-pin.json` still names `9040bd3f0000dbefe908f42ac562205a54b2f9c0` at
`candidate_version: 0.1.0-candidate.1` with `status: REVIEW_ONLY` and `normative_admission: false`
at the tagged revision, and re-pointing it is an open programme item rather than a completed one.
The section 6 owner decisions — the disposition of the rescue-pinned unreachable commits and the
`integration` layer / requirements-baseline freeze — remain open, and a tag is a
configuration-management identity rather than an approval: signing, independent review and product
acceptance are all still NOT RUN and hardware remains NOT_QUALIFIED. The measured identities are
recorded in `docs/governance/release-1.0.0-baseline-2026-12-18.md` section 9.

## 6. Estate hygiene dispositions

**Recorded, not executed.**

### 6.1 The rescue refs — KEEP, but they are not tags

**Disposition: KEEP.** The count of 59 is confirmed; their kind is not. Measured
2026-12-18 from `C:\workspace\estate-recovery-2026-12-18\`, the 59 refs live
**inside three bundle files** under the namespace `refs/rescue/...`, not as tags
anywhere:

| Bundle | `refs/rescue/*` count |
| --- | --- |
| `ZARC-rescue-refs-2026-12-18.bundle` | 25 |
| `ZARC-Studio-rescue-refs-2026-12-18.bundle` | 23 |
| `OAIF-rescue-refs-2026-12-18.bundle` | 11 |
| **Total** | **59** |

Measured directly: `git bundle list-heads <bundle> | grep -c refs/tags/` → **0**
for each bundle. Groups present are `refs/rescue/<repo>-2026-12-18/...`,
`refs/rescue/prebundle-2026-12-17/...` and
`refs/rescue/zarc-residual-final/01..14-...`. So there is no
`archive/2026-12-18/rescue-*` **tag** to keep or delete — the estate has zero
tags in all four repositories (§3) — and the disposition applies to the bundle
artifacts.

Basis for KEEP, unchanged in substance: 6 of the 7 bundle-only heads were
unpinned before re-bundling, and a bundle is not a backup. Deleting the bundles
would destroy the only remaining copies of unreachable work; the retained
bundles are the archive of that work. Action for the owner-side backup process:
the three `.bundle` files plus `workspace-docs-backup-2026-12-18.tar.gz` should
be copied to a location outside the working host, since a bundle on the same
disk as the tree it recovers is not an independent backup. That copy is not
performed here.

### 6.2 The flagged private key — FLAG ONLY

**Disposition: FLAG ONLY.** Nothing was committed, moved, deleted or rotated.

Measured: `C:\workspace\signing-keys-studio\` holds three files —
`rc-20261217-private.pem` (119 bytes, header `-----BEGIN PRIVATE KEY-----`,
i.e. a live PKCS#8 private key), `rc-20261217-private.public.pem`, and
`rc-20261217-record.json`, which binds them to a ZARC-Studio artifact manifest
for revision `77bfac4ee7658e85426a9f62a9c225fc1ad2ef37`, channel `candidate`,
with a recorded `keySha256`
`48aa975f83579f85dd0cfd0d014340ef86c4db25eaf6e23e7a9e50028664f6be`.

The finding, stated precisely: the private half of a release-signing key sits in
plaintext in a working directory on the release host, adjacent to the trees it
can sign, and its public half is trusted by an artifact manifest. That
co-location is the exposure; no evidence of compromise is claimed or measured
here. Verified clean: the key is **not** tracked in any estate repository —
`git ls-files` in ZARC, ZARC-Studio and OAIF finds no `private.pem`, and
`C:\workspace` itself is not a git repository, so nothing is inside a tracked
tree at present.

**Who must rotate it:** the project owner (the sole human maintainer and only
key custodian; WP-09.09 signer-identity work is still DEFERRED per
`docs/governance/delegated-decisions-2026-12-17.md` §8). A delegated agent must
not rotate, publish or retire it, because any agent that could rotate it could
also have forged the artifacts it previously signed. Rotation sequence for the
owner: generate a new keypair outside the working host, re-sign or explicitly
retract the `rc-20261217` manifest, publish the new public half where verifiers
trust it, then destroy `rc-20261217-private.pem`. Until then, treat the
`rc-20261217` signature on that candidate manifest as attributable but not
confidentiality-intact.

### 6.3 Digest pins and the Studio pin keys — regeneration rule after promotion

**Census as actually measured** (the delegation's "~620 digest pins" is not
reproducible; the true figure for externally-referenced digest pins in ZARC is
**242**):

| Pin class | Count | Source of measurement |
| --- | --- | --- |
| `uses: <action>@<40-hex>` references in `.github` | 189 | regex census over the 59 tracked workflow files |
| distinct `action@sha` pairs those resolve to | 8 | same census |
| pip lock `--hash=sha256:<64>` entries | 51 | 7 files under `.github/dependencies/` |
| container `@sha256:<64>` image digests | 2 | repo-wide |
| **Total externally-pinned digests** | **242** | |

For contrast, and as the likely origin of the 620 figure: 1067 forty-hex strings
appear in `docs/design/engineering-services/implementation-assessments.json`
(revision-bound assessment pins, governed by the assessment-pin drift ledger,
not by the action-pin gate) and 6077 across `docs/governance/*.json`. Those are
evidence citations, not supply-chain pins, and must not be regenerated as if
they were pins — rewriting them would destroy the historical binding they exist
to preserve.

**Regeneration rule recorded (applies after any promotion to `main`):**

1. Action pins and pip lock hashes are regenerated only by the owning
   toolchains — `src/engineering/tooling/dependencies/` (another agent's write
   set this hour) and the dependency-refresh path — never by hand, and never by
   copying a moving tag. `tests/test_action_pin_consistency.py` enforces
   full-40-hex `uses:` refs, exactly one revision per action, and the `actions/`
   org only; any regeneration must keep that suite green.
2. A promotion does **not** itself invalidate pins; only a deliberate upstream
   refresh does. Do not mass-repin as release cosmetic work — each repin needs
   its upstream release recorded and the consuming workflows re-verified before
   their results are relied on, per `docs/verification/configuration-control.md`
   ("When changing a pin, record its upstream release and verify the
   corresponding workflows").
3. `.github/zarc-studio-pin.json` keys **inside `frozen_baselines`** are
   composite `"<workflow>.yml:<job>"` strings — measured exactly one entry,
   `"verify-studio-journeys.yml:legacy-browser"` →
   `9ba97ed85997a7c002fce5f4be40e25dc737a5fb`. Because the key is a workflow/job
   **name**, renaming or splitting that workflow or job orphans the entry
   silently: the lookup misses, the drift warning is lost, and the freeze stops
   applying. Any change to that workflow's file name or job id must move the key
   in the same commit. `studio_commit` and `max_commits_behind_main` are read by
   `.github/workflows/verify-repository-inventory.yml` via `python3 -c
   json.load(...)` and by the other three consumers named in the file's own `//`
   note — so the pin file is a load-bearing interface, not a scratch value.
4. After the `1.0.0` tags exist (§5), cross-repo pins must be re-pointed to the
   tagged commits, and `SECURITY.md` plus `configuration-control.md` historical
   citations stay commit-addressed — tags are for publication, commits are for
   citation.

## 7. Measurement reconciliation

Every figure the delegation supplied was re-measured. Outcome: 8 confirmed, 5
corrected.

| # | Delegation stated | Measured 2026-12-18 | Verdict |
| --- | --- | --- | --- |
| 1 | `origin/main` == `origin/pre-main` == `963d1cf8` | both `963d1cf80fe28f87cd00ff32fe1966e0c8151839` | **confirmed** |
| 2 | tag `requirements-v3.0.0` no longer exists; 0 remote tags estate-wide | no local/remote tag ref; `gh api .../tags` = 0 for ZARC, ZARC-Studio, OAIF, `.github` | **confirmed** |
| 3 | `ceec6f61860ffd3cd5a6f7ee27c678ae7d284592` is a commit | `cat-file -t` → `commit`; `-e ^{commit}` succeeds | **confirmed** |
| 4 | `SECURITY.md` already repaired to cite the commit | line 13 cites the commit with a retired-namespace note | **confirmed** |
| 5 | organisation repos: 7 over 3 layers | 4 repos (`ZARC`, `ZARC-Studio`, `OAIF`, `.github`); no layer vocabulary | **corrected** |
| 6 | 59 `archive/2026-12-18/rescue-*` **tags** | 59 `refs/rescue/*` **refs inside 3 bundles**; 0 tags; 0 tag refs inside the bundles | **corrected** (count right, kind wrong) |
| 7 | ~620 digest pins | 242 externally-pinned digests (189 action refs → 8 distinct, 51 pip hashes, 2 image digests) | **corrected** |
| 8 | `rulesets` returned an empty collection, so the doc's "empty collection" text must be fixed | rulesets returns **2** records: 28479599 `Protect default branch` (branch) and 28480708 `Immutable release and baseline tags` (tag), both `enforcement: disabled` | **corrected** |
| 9 | `required_pull_request_reviews` is `null` on ZARC main | **present**: `required_approving_review_count: 1`, `require_code_owner_reviews: true`, `dismiss_stale_reviews: true`, `require_last_push_approval: false` | **corrected** |
| 10 | no CODEOWNERS file, so the approving-review count was deliberately not enabled | a root-level `CODEOWNERS` **is tracked** (blob `0f80d0b4887e8e3d79dc0d97aad9779e2e96dd83`, paths owned by `@zarc-labs/maintainers`), and the review count **is** enabled at 1 | **corrected** |
| 11 | `required_status_checks.contexts == ["Required consolidated verification verdict"]`, strict `true`, `enforce_admins` `false`, `restrictions` null | exactly so; `checks[0].app_id` = 15368 (GitHub Actions) | **confirmed** |
| 12 | Studio/OAIF likewise protected | both: same single context, `strict: true`, `enforce_admins: false`, `required_approving_review_count: 1`, code-owner reviews on | **confirmed** |
| 13 | open issue #345 asks for this approval | #345 is **CLOSED / COMPLETED** since 2026-12-08T18:41:38Z | **corrected** |
| 14 | `inventoried_at` last refresh 3 days stale | no `inventoried_at` field exists in ZARC; `zarc-labs/.github` `pushed_at` = 2026-12-18T11:57:21Z (same day) | **corrected** |
| 15 | version authorities (pyproject / package.json / CMakeLists) | all three read `1.0.0` at their tips | **confirmed** |

## 8. Handed back — changes this record deliberately did not make

These are decisions that require an edit outside the authorised write set
(`docs/requirements/approval.json`, new `docs/governance/*`,
`docs/verification/configuration-control.md`), or that require a human key.

| Follow-up | Where it must land | Why it was not done here |
| --- | --- | --- |
| Populate `.github/allowed-signers/requirements-v3.0.0-terminology-draft.1` with the owner-enrolled principal, at the path the verifier derives from `BASELINE` | `.github/allowed-signers/` | `.github/` belongs to another agent this hour; the existing file is named for the wrong baseline id |
| Owner key enrollment (WP-09.09) — prerequisite to any formal `approval.json` mutation | owner side, `docs/governance/owner-signing-key-enrollment.md` | requires a human key; still DEFERRED per the 2026-12-17 record §8 |
| The formal signed approval itself: `status APPROVED` + `signer` + `approved_at` + `selected_scope` + SSH signature, **together with** 382 `DRAFT`→`BASELINED` register rows, DOCX/PDF republication and re-hashing, and the paired `baseline.json` act states | `docs/requirements/`, `docs/architecture/` | mechanically coupled across controlled, hash-bound artifacts; the verifier rejects a partial version of each (see the §2 table) |
| Implement the `integration` layer declaration — i.e. first create a repository inventory that has a layer dimension, then declare `zarc-labs/.github` in it | `src/engineering/...` plus a new tracked inventory file and a test | the cited files do not exist (§4); `src/` is outside this write set |
| Mark `.github` exempt from verdict-bearing in any inventory assertion | the inventory gate + its test | `.github` declares no workflows; a naive row makes the assertion FAIL (§4, items 1-2) |
| Rename or annotate `requirements_baseline.previous_tag` / `previous_tag_commit` so the key names stop asserting a tag | `docs/architecture/baseline.json` (and the `tag`/`tag_commit` writers in `baseline_approval.py:189-190`) | outside this write set and hash-bound; other agents read these keys now (§3) |
| Re-point `studio_commit` and the OAIF review pin to the tagged commits once `1.0.0` tags exist | `.github/zarc-studio-pin.json`, `docs/oaif-review-pin.json` | tags do not exist yet; measured 11 behind with tolerance 50, so nothing is broken today (§6.3 item 4) |
| Rotate `signing-keys-studio/rc-20261217-private.pem` and re-sign or retract the `rc-20261217` candidate manifest | owner side only | FLAG ONLY by decision (§6.2); an agent must not rotate a key whose history it could forge |
| Copy the three rescue bundles and the workspace docs backup off the working host | owner-side backup location | a bundle on the same host as its tree is not an independent backup (§6.1) |
| Enable rulesets 28479599 and 28480708, and decide the canonical promotion route | platform settings | tracked in [#1467](https://github.com/zarc-labs/ZARC/issues/1467); both remain `enforcement: disabled` |

## 9. Documentation-gate compliance and verification

- No `tests/` file was added or changed by this record, so
  `docs/verification/test-command-map.json` / `.md` are correctly untouched.
- No per-file register row is required for a new `docs/governance/` document.
  Verified two ways: `docs/standards/naming-exceptions.json` has 30 `files` and 5
  `directories` entries and contains **no** row for the 2026-12-17 anchor, which
  is nevertheless merged and green; and `valid_filename()`
  (`src/engineering/tooling/publication/check_terminology.py:359-370`) accepts
  `[a-z0-9]+(?:[.-][a-z0-9]+)*` names structurally, so unrecorded files are
  judged at scan time rather than by registry membership. Both new file names
  satisfy that pattern.
- Completed local validations, run to exit on 2026-12-18 at this revision (no
  dispatched or in-flight run is cited anywhere in this record):
  `python docs/verify_requirements.py` → PASS, exit 0, "Approval: PENDING;
  acceptance: NOT RUN"; `python -m engineering governance approval-vocabulary` →
  PASS (the two controlled records agree, owner direction and formal approval
  kept distinct); `python -m engineering governance baseline-approval status` →
  signature NOT RECORDED, verification NOT RUN, review NOT RECORDED, freeze NOT
  RECORDED, product acceptance NOT RUN; `python -m pytest -q
  tests/test_repository_naming.py tests/test_terminology_inventory.py
  tests/test_review_inventory.py` → 45 passed / 62 subtests;
  `tests/test_approval_vocabulary.py tests/test_baseline_approval.py` → 33 passed
  / 13 subtests; `tests/test_freeze_readiness_gate.py
  tests/test_publication_consistency.py
  tests/traceability/test_publication_governance.py` → 112 passed / 352 subtests.
- One correction to the campaign's working assumptions: `pytest -t .` is **not**
  a valid invocation here — pytest 9.2.0 rejects `-t` as an unrecognized
  argument, and no `pytest.ini` / `setup.cfg` / `tox.ini` / `[tool.pytest]`
  addopts supply it. The `tests/platform` stdlib shadowing is avoided in CI by
  `PYTHONPATH=src` (see `.github/workflows/verify-renode-host.yml`), which is how
  the runs above were executed (Windows separator: `PYTHONPATH="src;."`).

## 10. Untouched-state attestation

This record changed no §30 baseline state and no controlled requirements
artifact. `docs/requirements/approval.json` remains byte-identical to its
base-revision blob `20a49c68ca83fe283dad9046fb1c45024064bc6e`
(`signer: null`, `approved_at: null`, `status: PENDING`, `signature: null`,
`acceptance_evidence: NOT RUN`). `requirements.csv`, `clauses.csv`,
`needs.csv`, `vocabulary.csv`, `trace.csv`, `manifest.json`, `README.md` and the
DOCX/PDF artifacts were not read into the edit path at all;
`docs/architecture/baseline.json` is unmodified. No tag was created, no
release published, no branch promoted, no remote branch protection or ruleset
altered, no key committed or rotated, and no file outside
`docs/governance/` and `docs/verification/configuration-control.md` was written.

Approval remains PENDING, signatures absent, independent review NOT RECORDED,
product acceptance NOT RUN, conformance C0, freeze unrecorded. Machine checks
prove structure, not judgement (ADR-0016); this document is delegated owner
governance, not independent review.

## 11. M-09 ownership registry — ODR-1 and ODR-R1 executed

This section is appended after §10 and therefore **extends** the two attestations
above it: the writes made for these decisions are
`docs/governance/component-ownership-registry.json` and
`tests/test_component_ownership_registry_gate.py`, so §8's "changes this record
deliberately did not make" no longer includes the registry, and §9's "no `tests/`
file was added or changed by this record" is true only of §1–§10, not of this
section. No §30 baseline state and no controlled requirements artifact changed.

`docs/governance/component-ownership-registry.json` shipped (finding M-09) with two
`OWNER-DECISION-REQUIRED` records. Both are owner decisions inside the delegated
scope — repository ownership of engineering components — and neither is a signature,
an assessor statement, or a §30 baseline act, so both were taken here.

### 11.1 ODR-1 — CMP-X05, requirements-quality analysis: **ZARC is authoritative**

The question was which #1208 statement controls: "preserve the two analyzers'
differing input/output contracts and licensing obligations" (baseline) versus
"consolidate Python engineering libraries under the ZARC engineering engine"
(addendum language strategy).

**Decision.** Authority consolidates in `zarc-labs/ZARC` at
`src/engineering/tooling/verification/requirements_quality.py`;
`zarc-labs/ZARC-Studio tools/requirements_quality.py` is recorded as a
revision-pinned consumer/adapter, not a second authority. **Neither file is
deleted.** The tension dissolves rather than one clause beating the other: #1208
objectives 1 and 5 are "one authoritative source of truth" and cross-repository
consumption as *revision-pinned artifacts*, which is an ownership claim, while the
"preserve" clause is about not flattening two contracts into one — it never says the
two contracts are co-equal authorities.

**Measured at this revision.** Exactly one tracked file matches the CMP-X05 detection
pattern `src/engineering/**/*requirements_quality*.py`, so reclassifying the record
from `OWNER-DECISION-REQUIRED` to `DEFINED` introduces no `IMPLEMENTATION_DRIFT`.
The ZARC path exists at the working revision and at bound revision
`2eb68bfb2e12ce7890c8d2c401d35dc739f3e151`; the Studio path is reported as a
`FOREIGN_PATH` finding with status `NOT VERIFIED` and is never gated, because a
sibling repository moving is not a ZARC CI failure.

**What is NOT done.** The Studio-side conversion to a revision-pinned adapter — a
Studio reader of the ZARC contract plus its own `sdk-manifest`-style pin — has not
been implemented, and no Studio file was written. This record states the rule; the
implementation is a separate change in the other repository.

### 11.2 ODR-R1 — CMP-X22, identical cross-repository governance copies: **per-group canonical host**

**Decision.** For each exact-blob group the canonical host is the repository that owns
the record's subject matter; for ZARC-owned governance records that is
`zarc-labs/ZARC`, and the other side consumes a blob-pinned copy. The registry entry
now points at the machine-readable enumeration
(`docs/governance/prog-e/duplication-cross-repo-baseline.json`) instead of a prose
sentence that claimed "46 groups", so the count is read from the baseline rather than
restated. Absence of the cited file at a bound revision fails the gate; the prose form
could not.

**Measured.** The baseline path exists at the working revision and at `2eb68bfb`;
the gate reports `PASS — 0 violation(s), 22 reported finding(s)` and in strict mode
reproduces exactly the two `ACCEPTED_DEVIATIONS` entries (`PATH_GRAMMAR_INVALID`
CMP-X19, `IMPLEMENTATION_DRIFT` CMP-X08), which is what
`test_accepted_deviation_ledger_is_exact` asserts.

**Dated amendment, 2026-12-28.** The paragraph above was true at its own measurement and is
superseded on three counts, so it is corrected here rather than rewritten in place. Re-measured
during the Edition 6 realization campaign: the ledger holds **three** entries, not two, because
`("IMPLEMENTATION_DRIFT", "CMP-X19")` was added for two Edition 6 interop bindings
(`src/engineering/simulation/oaif6_can_binding.py`, `src/engineering/simulation/oaif6_someip_diagnostics.py`)
that match CMP-X19's capability glob and belong to it, yet cannot be listed in
`authoritative_owner.paths` -- both are absent at this record's own historical anchor `2eb68bfb`, and the
gate fails `ZARC_PATH_MISSING_AT_BOUND_REVISION` for any post-anchor path. The gate is unchanged; the
entry is reviewed, must reproduce, and self-fails as `ACCEPTED_DEVIATION_STALE` the moment it is closed
(proven: listing the two paths anyway yields `ACCEPTED_DEVIATION_STALE` plus
`ZARC_PATH_MISSING_AT_BOUND_REVISION` and `FAIL`). The `PATH_GRAMMAR_INVALID` CMP-X19 entry's countable
claim also went stale here: its "measured: 12" for `*oaif*` files under
`src/engineering/tooling/verification/` is 23 at the 2026-12-28 tree, which is why the reason text now
carries both numbers with their dates. And the finding count moved from 22 to 24. Re-measured command,
run from the repository root with `PYTHONPATH=src`:
`python -B -c "from pathlib import Path; from engineering.tooling.governance import ownership_registry as g; r=g.validate(g.load_json(Path('docs/governance/component-ownership-registry.json')), Path('.'), strict=True); print(r['result'], len(r['violations']), len(r['accepted_deviations']), len(r['findings']))"`.
No reviewer, approver or review date is recorded by this amendment either; the anchor decision it needs is
still open.

**What is NOT done.** Converting the Studio-side copies from independently editable
files to revision-pinned consumption is open work in `zarc-labs/ZARC-Studio`; nothing
in that repository was touched. Consequently the `review` field still reads `NOT RUN`:
the remaining blocking scope is implementation, not ownership.

### 11.3 Deliberate limits of these decisions

Both records remain *ownership* statements. Neither asserts that the duplication
baseline's 46-group census is semantically justified (that disposition lives in
`docs/governance/duplication-semantic-dispositions-2026-12-18.md`), nor that the
CMP-X08 and CMP-X19 registry grammar defects are repaired, nor that any human
reviewer agreed with either decision. No reviewer, approver or review date is
recorded in the registry or in this section, per the standing rule that a
disposition may not be manufactured: the gate that reads the registry never asks for
one, and the `review` key continues to say `NOT RUN` and names the blocking scope.
