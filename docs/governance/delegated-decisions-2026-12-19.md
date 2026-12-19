# Delegated owner-decision record — 2026-12-19

Status: controlled governance record. This document records the owner decision
taken under the 2026-12-19 delegation that the 2026-12-18 record explicitly
handed back: the canonical promotion route for `main`, and the disposition of
the two disabled repository rulesets tracked in
[#1467](https://github.com/zarc-labs/ZARC/issues/1467). It is a successor
record, not a mutation of
`docs/governance/delegated-decisions-2026-12-18.md`.

It does not and cannot change any §30 baseline state: formal requirements
signing remains NOT RECORDED, `docs/requirements/5.0.0/approval.json` remains
unsigned and `PENDING`, independent human review remains NOT RECORDED, product
acceptance remains NOT RUN, conformance remains C0 and the requirements freeze
remains unrecorded. No reviewer, approver or `review_date` disposition is
recorded here; delegation covers the decision, not an attestation that a person
examined each item.

The decider is a delegated-agent provenance token
(`DELEGATED_AGENT_OWNER_2026-12-19`). No human identity is asserted as the
authority for any decision in this document.

## 1. Delegation

On 2026-12-19 the project owner issued: "Just taken every recommended decision
on behalf of me." That delegation is exercised here for the one decision the
2026-12-18 record left open. Its ceiling is the one already written in that
record and is treated as binding: the record "does not and cannot change any
§30 baseline state", delegation "does NOT extend to fabricating verdicts,
acceptance, or external assessments", and reviewer attribution is never
delegated.

Authority basis inspected: `docs/governance/delegated-decisions-2026-12-18.md`
§8, whose final row hands back "Enable rulesets 28479599 and 28480708, and
decide the canonical promotion route — platform settings — tracked in #1467",
and `docs/verification/configuration-control.md` §Protected main, which states
that promotion "stays a server-side fast-forward of `main` to the verified
`pre-main` tip" and that "the verdict for the tip being promoted must be read
before the ref is moved".

## 2. Decision — the canonical promotion route

**Decision (recorded).** The canonical promotion route for `main` is the one
already in force and measured below: a **server-side fast-forward of `main` to
the `pre-main` tip, performed under the administrator bypass**
(`enforce_admins.enabled` = `false`), with **legacy branch protection retained
as the enforcement mechanism for non-administrators**. Neither of the two routes
proposed in #1467 is adopted as written.

Measured at base revision `94fdff49312aab8ce272e8b84e28fd7ec7e639cd` (local
`pre-main`, equal to remote `pre-main`), against `main` at
`119d315f68c1a62ecc693df130ab36b580fc4849` and the live GitHub organisation.
Reproduce every row with the command shown.

| Property | Measured value | Reproduce with |
| --- | --- | --- |
| Legacy protection enabled | `true` | `gh api repos/zarc-labs/ZARC/branches/main/protection --jq .required_status_checks` |
| Required contexts | exactly one, `Required consolidated verification verdict` | same |
| `strict` | `true` | same |
| Verifier app | `app_id` `15368` | same |
| Approving reviews required | `1`, with code-owner review and dismissal of stale reviews | `... --jq .required_pull_request_reviews` |
| `enforce_admins` | `false` | `... --jq .enforce_admins.enabled` |
| Deletions / force-pushes | both blocked | `... --jq .allow_deletions.enabled`, `... --jq .allow_force_pushes.enabled` |
| `restrictions` | `null` | `... --jq .restrictions` |
| Ruleset 28479599 | `enforcement: disabled`, target `branch`, `~DEFAULT_BRANCH` | `gh api repos/zarc-labs/ZARC/rulesets/28479599` |
| Ruleset 28480708 | `enforcement: disabled`, target `tag`, `~ALL` | `gh api repos/zarc-labs/ZARC/rulesets/28480708` |

**Route 1 of #1467 is rejected** — "keep fast-forward promotion and make
protection deletion/force-push-only". Adoption would *weaken* the gate: it
removes the required verdict context and the approving-review requirement that
are presently enforced for every non-administrator. The delegation's standing
rule is that gates are hardened or left alone, never weakened. Fast-forward
promotion does not require the weakening, because the administrator bypass
already permits it.

**Route 2 of #1467 is rejected** — "move promotion to PRs ... then enable the
ruleset". Ruleset 28479599 carries a `pull_request` rule, which forbids the
direct fast-forward promotion the estate CI model depends on. Its
`required_status_checks` contexts (`verify`, `verify-architecture`,
`terminology`) are reported by no workflow on a pull request, so they can never
be satisfied. Enabling it as written deadlocks the repository, which is #1467's
own analysis and was re-confirmed here by reading its rule list. Modifying it to
a single context would still force PR-based promotion, contradicting the CI
model in which the consolidated verdict fires only on `push: [main]`; a
`pre-main` merge yields zero runs there.

The substantive requirement route 2 was reaching for — one required context, the
aggregate verdict, plus an admin bypass actor — is already satisfied by the
legacy protection measured above. Adopting it through legacy protection rather
than the ruleset achieves the same enforcement without the deadlock.

## 3. Ruleset dispositions

**Ruleset 28479599 (Protect default branch): remains `enforcement: disabled`,
by decision.** It is recorded as unenabled intent, not as a gap. Its `pull_request`
and `code_scanning` rules cannot be satisfied under the estate's CI model, so
enabling it would break promotion rather than harden it. The legacy protection in
§2 is the enforcement mechanism and is retained unchanged.

**Ruleset 28480708 (Immutable release and baseline tags): remains `enforcement:
disabled`, deferred deliberately.** Its conditions are `include: ["~ALL"]` with
`exclude: []`, so it cannot distinguish a release tag from an archive tag: it
would apply deletion, `non_fast_forward` and `update` rules to all 35 tags on the
repository, including the `archive/2026-12-18/*` preservation tags measured
below. Freezing preservation refs against correction is not a hardening the
estate wants as a side effect of this decision. Narrowing the conditions to a
release-tag pattern is a separate configuration change and is handed back in §5.

Tag state measured for that disposition: 35 remote tags, of which 33 are
`archive/*` preservation tags; the non-archive tags are `rescue/wfdecl-56b07541`
and `v1.0.0` (tag object `f71a559f`, commit `30db685b`, an ancestor of `main`).
`v0.1.0` and `v0.3.0-rc.1` are absent from the remote **by design** — the
pre-1.0.0 tag namespace was retired on 2026-12-18, so a historical baseline is
cited by commit and tree, never by tag name. Their absence is therefore not a
loss finding and must not be reported as one. Reproduce with
`git ls-remote --tags origin`.

## 4. What this record does not do

- It does not enable, disable or edit any ruleset. Both remain `disabled`; this
  record states why that is now a decision rather than an oversight.
- It does not change any branch-protection setting. The measured legacy state in
  §2 is adopted as-is.
- It does not promote `main`. Promotion requires a settled verdict for the tip
  being moved, per §Protected main, and at the time of writing the consolidated
  run at the then-current `main` tip had not concluded.
- It records no reviewer, approver or `review_date` disposition.
- It touches no §30 verification state and no hardware-dependent task.

## 5. Handed back

| Follow-up | Where it must land | Why it was not done here |
| --- | --- | --- |
| Narrow ruleset 28480708 to a release-tag pattern, then enable it | platform settings, `.github`-side ruleset configuration | its `~ALL` conditions cannot separate release tags from the 33 archive preservation tags; narrowing is a distinct configuration change |
| Close #1467 with this decision | issue tracker | closing an issue is a disposition on the tracker, recorded here rather than asserted by an edit |
| Promote `main` to the settled `pre-main` tip | platform ref move | gated on a concluded consolidated verdict for the tip being moved |

## 6. Verification

The register gate was run against this record's base revision and is green:
`PYTHONPATH=src python -m engineering.tooling.governance.review_register --check`
reported `findings: []` with 2881 rows against 2882 tracked paths at tip
`94fdff49` (the difference being the register manifest itself, which cannot
digest itself). The re-publish that carries this record is the branch's last
commit, per the register protocol.

Provenance: DELEGATED_AGENT_OWNER_2026-12-19

Signed-off-by: ZARC Agent <agent@zarc-labs.dev>