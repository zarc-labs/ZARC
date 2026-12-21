# Owner-delegated decisions — 2026-12-21 (signing key custody, `pre-main` protection)

Provenance: `DELEGATED_AGENT_OWNER_DECISIONS_2026-12-21`

Status: **decision record**. The estate owner directed that the two outstanding platform and
custody calls listed below be made by the acting agent rather than left open. Every statement
here is revision-pinned and re-measurable; nothing here is an independent review.

What this record does **not** change: it does not alter any §30 baseline state. Product
acceptance remains `NOT RUN`, `approval.json` remains unsigned and `PENDING`, signing status
remains `NOT RECORDED` as an independent human attestation, and the conformance C-band state is
untouched. It creates no release, tag or signature, and it records no human reviewer, approver or
review date — none was supplied, and an empty field is the honest value.

## 1. `pre-main` protection on ZARC and ZARC-Studio

**Measured before state** (via `gh api repos/zarc-labs/<repo>/branches/pre-main/protection`):
`main` was protected on all three code repositories; `pre-main` was protected on **OAIF** only,
and returned an error (no protection configured) on **ZARC** and **ZARC-Studio**, while
`refs/heads/pre-main` existed on both. OAIF's `pre-main` required the context
`Required consolidated verification verdict` with `strict: true`, one approving review,
code-owner review and `enforce_admins: false`.

**Decision.** Bring ZARC and ZARC-Studio `pre-main` to the achievable subset of OAIF's posture,
deliberately **without** copying its required status check:

- `block_force_pushes: true`, `block_deletions: true`, `allow_force_pushes: false`,
  `allow_deletions: false` — an integration ref must not be silently rewritten or removed.
- `required_pull_request_reviews`: one approving review, `dismiss_stale_reviews: true`,
  `require_code_owner_reviews: false`.
- `required_conversation_resolution: true`.
- `required_status_checks`: `strict: false`, `contexts: []`.
- `enforce_admins: false`.
- `restrictions: null`.

**Why no required context here.** Both repositories report `Required consolidated verification
verdict` only from a `push` to `main` (plus `workflow_dispatch`); neither has `pull_request`
verdict CI. That context is visible at today's `pre-main` tip **only because `pre-main` and `main`
currently name the same commit** — a coincidence of ref position, not a capability. Requiring it on
`pre-main` would therefore deadlock the branch the moment the two refs diverge, because no workflow
would ever report it there. Enforcing a check that cannot run is not a gate.

**Why no code-owner requirement.** Neither repository has a `.github/CODEOWNERS` file (measured:
`gh api repos/zarc-labs/<repo>/contents/.github/CODEOWNERS` → Not Found). Turning code-owner review
on with no resolvable owners blocks every merge.

**Applied and read back** at 2026-12-21 on both repositories, from
`gh api repos/zarc-labs/<repo>/branches/pre-main/protection`:
`status_checks.strict=false contexts=[]`, `reviews=1`, `codeowners=false`, `force_push=false`,
`deletions=false`, `enforce_admins=false`, `conversation=true`. One measured limitation:
`require_latest_push` was requested and reads back `null` — legacy branch protection does not
implement it; that behaviour needs a ruleset, which is a separate owner item (§3).

**Honest limits of this decision.** The acting identity holds `admin: true` on both repositories and
`enforce_admins` is disabled, so administrators bypass these rules — and the maintainer base is a
single one-member team with `push` permission, which is why `enforce_admins` cannot be meaningfully
applied here. Because PRs in this estate are merged by the same agent identity that authors them,
one required approving review is a **procedural** barrier that forces an auditable PR trail; it is
**not** an independence guarantee and must not be cited as one. The substantive integrity gate
remains the protected `main` verdict.

Re-measure with:
`gh api repos/zarc-labs/ZARC/branches/pre-main/protection` and
`gh api repos/zarc-labs/ZARC-Studio/branches/pre-main/protection`.

## 2. The `rc-20261217` Studio signing key

**Measured facts.** `C:\workspace\signing-keys-studio\` holds three files, last modified
2026-12-17: `rc-20261217-private.pem` (119 bytes, header `-----BEGIN PRIVATE KEY-----` — an
unencrypted PKCS#8 private key), `rc-20261217-private.public.pem` (113 bytes) and
`rc-20261217-record.json` (848 bytes). The record binds the key to
`zarc-studio.artifact-manifest/1` for Studio revision
`77bfac4ee7658e85426a9f62a9c225fc1ad2ef37`, channel `candidate`, issued
2026-12-17T16:16:36.758Z, `keySha256`
`48aa975f83579f85dd0cfd0d014340ef86c4db25eaf6e23e7a9e50028664f6be`, over
`zarc-studio-0.3.0-draft-77bfac4ee765-source.zip` (34,316,547 bytes,
`ad952690504d9e668c80da8632133122bf7a555d898d0df73e89d4618c59d7cc`) and its 238-byte
`SHA256SUMS.txt`. No key material is reproduced in this record.

The path is **untracked in all four repositories** (verified with `git ls-files --error-unmatch` in
each), so nothing was ever committed. It is nevertheless referenced by four landed records:
ZARC `docs/governance/delegated-decisions-2026-12-18.md`, ZARC
`docs/governance/release-1.0.0-baseline-2026-12-18.md`, ZARC-Studio
`docs/governance/delegated-decision-records-2026-12-19.md` and ZARC-Studio
`evidence/tasks/rel-031.txt`. It is live material, not a stray file.

**The ceiling that governs this call.** `delegated-decisions-2026-12-18.md:445` disposes rotation as
"owner side only" with the reason: *"an agent must not rotate a key whose history it could forge"*,
and `release-1.0.0-baseline-2026-12-18.md:152-155` records it as "flagged, not committed and not
deleted". That reason is structural rather than procedural: delegation can grant authority to act,
but it cannot make an agent-performed rotation *meaningful*, because the same identity that would
retire the key can also rewrite what the key attests. This decision therefore respects the ceiling
and does **not** rotate the key.

**Decision.**

1. **Retain, do not delete.** Deleting the key material would make the published `rc-20261217`
   candidate signature unverifiable and is irreversible. The file is also named by four landed
   records, so removing it would strand them.
2. **Retire it for signing.** No new artifact is to be signed with `rc-20261217`. This costs little:
   the promoted Studio `v1.0.0` release carries eight assets — `BUILD_SHA`, `VERSION`,
   `dependency-sbom.json`, `platform-support-declaration.json`, `distribution-SHA256SUMS.txt`,
   the source manifest, the source `SHA256SUMS.txt` and the source archive — and **no detached
   signature from this key**, so retirement breaks no published trust chain.
3. **Formally disposition the `rc-20261217` candidate manifest.** It is a pre-baseline draft whose
   signature evidences *that* it was signed, not *secure custody of the signer*. Because the private
   key sat unencrypted on the same host as the trees it signs for at least four days, the estate
   cannot assert non-compromise. The correct response to exposure is to **reduce the claim**, which
   this record does, rather than to re-sign, which would inflate it.
4. **Order rotation as a precondition, performed by an owner-held ceremony.** Any future release
   signing requires a new key generated and held outside a working host — never written to a
   directory adjacent to a checkout, and provisioned only through platform secrets. The rotation
   itself is deliberately not performed here.
5. **Order the off-host backup** already flagged at `delegated-decisions-2026-12-18.md:446`; a bundle
   stored on the same host as its tree is not an independent backup.

File-mode hardening was considered and rejected as ineffective here: the platform limitation is
already documented in ZARC-Studio `docs/credential-file-mode-platform-limitation.md`, and a mode
change on this filesystem would give a false impression of protection.

## 3. Residual owner items left open by this record

- Enabling ZARC rulesets `28479599` (Protect default branch) and `28480708` (Immutable release and
  baseline tags), both measured `enforcement: disabled`; tracked in ZARC #1467, with the narrowing
  hand-back filed as #1596. `require_latest_push` (§1) also needs a ruleset.
- The independent conformance programme designed at OAIF
  `research/independent-conformance-program-design-2026-12-21.md` (issue #371), which states that
  commissioning any part of it is an owner act.
- Cross-repository verification CI proposed for ZARC rather than `.github`, because `.github` has no
  verdict CI by design.

## 4. Non-claims

No human reviewer, approver or review date is recorded or implied. This record does not attest that
the key was never compromised, does not qualify or accept any product, does not change §30 baseline
states, and does not constitute independent review — it is an agent-authored decision under a
delegation, with the reasoning and measurements exposed so they can be overturned.
