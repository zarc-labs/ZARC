<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- SPDX-FileCopyrightText: 2026 ZARC contributors -->
# Requirements approval signing duty — delegated decision, 2026-12-25

Owner answer, recorded verbatim: **"Agent mints, you approve."**

That splits one duty the ceiling had left undivided. Minting a key is delegated; admitting it to the
trust anchor and producing the approval signature stay with the owner. This record states what was done
under the first half and exactly what the second half still consists of. Nothing in this change alters
any baseline state: `docs/requirements/approval.json` is not touched by it, and
`.github/allowed-signers/requirements` is not touched by it either.

## What was minted

An ed25519 key pair was generated on the owner's Windows host on 2026-12-25 at 11:49 local time with
`ssh-keygen -t ed25519 -N "" -C zarc-requirements-approval-2026-12-25`:

    public key  ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIDbTU5hs4L3bGTX+uaXfXiusWHaHWH3QScS3Umx3tPxS
    fingerprint SHA256:WL+Zo0hwWwKbBC/mzAjMN4DhJhsb3ooDPada5pMhneY (ED25519)

The private half is at `C:\workspace\signing-keys-requirements\zarc-requirements-approval-2026-12-25`,
is not in any repository, is not in any bundle or archive directory, and is not reproduced here. It is
retained on this host only; the owner decides whether to move or destroy it. Publishing the public half
and the fingerprint is not an admission — no file in the tree accepts this key yet.

## What was deliberately not done

`.github/allowed-signers/requirements` still contains comments and no admitted key. Its own text says
why: *"Deliberately empty. No signing key has been admitted for this revision, so an APPROVED record
cannot verify yet and the live approval stays honestly PENDING. The code owner admits a real key here
by reviewed change."* The README in that directory is the procedure. Admitting a key is therefore the
owner's act under this decision, not the agent's, and an agent that wrote the line first would have
changed the meaning of the anchor without the review the anchor's contract requires.

`docs/requirements/approval.json` was not edited. It remains `status: PENDING`, `signer: null`,
`signature: null`, `acceptance_evidence: "NOT RUN"`, `selected_scope: null`, and its `change_request`
still reads `NONE: no active change request authorizes this approval`. Those are product state, not
formatting: a signature produced over an unaccepted, scope-less decision would be manufactured
assurance, which the campaign constraints forbid outright.

## The admission line, validated rather than asserted

The owner (or an agent instructed to transcribe it) adds one line to
`.github/allowed-signers/requirements`:

    DELEGATED_AGENT namespaces="zarc-requirements-approval" ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIDbTU5hs4L3bGTX+uaXfXiusWHaHWH3QScS3Umx3tPxS zarc-requirements-approval-2026-12-25

`docs/verify_requirements.py:171 parse_allowed_signers()` was run against exactly this text as written
above, from the module at `origin/main`, not against a paraphrase: it returns
`({'DELEGATED_AGENT': [('ssh-ed25519', 'AAAA…tPxS')]}, [])` — admitted, **zero** problems. So the four
conditions the parser states are each satisfied: the principal matches `SIGNER_PRINCIPAL`
(`[A-Za-z0-9@._-]+`, line 111), the key type is in `SIGNER_KEY_TYPES` (line 109), the base64 material
decodes to 51 bytes, above the 32-byte floor, and the entry binds
`namespaces="zarc-requirements-approval"` (`APPROVAL_NAMESPACE`, line 108). The principal token is the
delegation identity used across this estate; no human identity is recorded here or in the anchor, which
is the standing rule for agent-authored governance.

Signing, once the owner chooses to sign, is `ssh-keygen -Y sign -n zarc-requirements-approval -f <key>`
over the canonical approval payload; `verify_freeze_readiness` and `baseline_approval` then read the
same anchor. This record issues no signature and authorises none.

## Measured baseline state at the time of writing

Taken from `origin/main` at `b8fdd7b3c76d36c9c2f374b97c975bc8e9b06a9a`, whose
`Consolidated main verification` run 51764192162 completed `success` at 2026-12-25, and not from any
working copy:

| §30 item | State |
| --- | --- |
| Requirements baseline tag for this revision | **not tagged** — no `v4.0.0` exists; remote tags are `v1.0.0` only in this repo |
| Approval signature over the snapshot | **absent**, and no anchor admits a key that could produce one |
| Acceptance evidence | `NOT RUN` |
| Independent / physical acceptance | `NOT RUN` |
| Selected scope | `null` |
| Active change request | `NONE` (issue #345 closed) |
| Trust anchor for this revision | comments only, zero admitted keys |

This table is the ceiling that `docs/governance/delegated-decisions-2026-12-18.md` records, and this
decision does not change it: minting a key makes a future signature possible, it does not make the
baseline accepted, approved, signed or released.

## Other owner answers taken in the same batch, 2026-12-25

- **Release publication:** *"Keep declarations-only."* `pyproject.toml` declares `4.0.0` and so do
  ZARC-Studio `package.json` and OAIF `oaif/__init__.py:25`, but no `v4.0.0` tag and no `v4.0.0` GitHub
  Release were created in any repo. OAIF keeps a `v3.0.0` tag whose only published Release object is
  still `v1.0.0`; that asymmetry stays as measured, per this answer.
- **Branch protection:** *"Leave disabled."* Both ZARC rulesets remain `enforcement: disabled` —
  `28479599 Protect default branch` and `28480708 Immutable release and baseline tags`. Measured
  correction to how this estate has sometimes been described: pushing directly to `pre-main` still
  emits `remote: - Changes must be made through a pull request.` and reports bypassing rule
  violations, so a legacy branch-protection rule is in force there independently of the ruleset list.
- **Dependency bumps:** *"All three except OAIF."* Landed: ZARC #1717 protobuf 7.37.0 → 7.37.1 as the
  coherent change set `5ebe77897` + `f7ca7c57f` (the lock alone was refused by
  `ProtobufPinCoherenceTests`; PR closed as superseded-by-content), and ZARC-Studio #950
  `actions/upload-pages-artifact` v5.0.0 → v5.0.1, whose tag→commit `184611a949513b20f61dfa428290541c8711cfdf`
  was verified against the upstream repository before merging. **Held: ZARC-Studio #949 babylonjs
  7.54.3 → 9.40.0**, because the option chosen was described as continuing to hold the engine major,
  and a major there crosses `tools/dependency-change-gate.mjs` `SENSITIVE_EXACT` plus the
  `graphics-runtime-engine` drift leg and the vendored first-load budget. OAIF #487 stays open as the
  owner-gated frozen re-pin manifest group.
