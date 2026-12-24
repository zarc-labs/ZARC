<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- SPDX-FileCopyrightText: 2026 ZARC contributors -->
# Requirements approval trust anchors

Every requirements baseline revision gets exactly one file here, named by the
`BASELINE` constant of the snapshot's verifier
(`docs/verify_requirements.py`). For the revision this tree carries that is
`requirements`, so the resolver reads `.github/allowed-signers/requirements`:
the version-identity unification set `BASELINE` to the unversioned snapshot
name, and `decision.baseline` in `docs/requirements/approval.json` carries the
same value. The baseline *revision* that file anchors is still
`requirements-v3.0.0-terminology-draft.1`; that revision string is not, and never
was, a filename here. The resolver is
`docs/verify_requirements.py:default_signers_path()`; the same convention is
used by `src/engineering/tooling/governance/baseline_approval.py` and by
`src/engineering/tooling/pipeline/verify_freeze_readiness.py`.

<!-- anchor-path: .github/allowed-signers/requirements -->

One file per revision is the security property, not bookkeeping: a public key
admitted here authorizes the signature check for that revision's approval and for
no other. `requirements-v3.0.0` is the historical file for the earlier tagged
3.0.0 release; it is deliberately not consulted for the revision this tree
carries, because the resolver derives its path from `BASELINE` (finding SIG-01 of
`docs/governance/formal-approval-mechanism-2026-12-12.json`). No record in this
repository extends that file's authority to any later release.

## Anchor files present now

Measured with `docs/verify_requirements.py:anchor_state()` at this revision, so a
reviewer can see which file the verifier consults and what each one admits:

| File | Anchor state | Admitted principals | Consulted for this revision |
| --- | --- | --- | --- |
| `requirements` | `EMPTY` | none | yes -- this is the path the resolver reads, and it admits no key, so an `APPROVED` record fails closed with "admits no key" |
| `requirements-v3.0.0` | `PRESENT` | `zarc-release-delegate-3.0.0` | no -- historical anchor for the earlier tagged 3.0.0 release |

The active anchor being `EMPTY` is the recorded state of the live approval, not an
omission to work around: `docs/requirements/approval.json` is `PENDING` with
`signer` null, and admitting a key here is an owner act (see "How a key gets
admitted").

## File format

OpenSSH `allowed_signers` grammar, one admitted key per line
(`man ssh-keygen`, AUTHSIGNATURES):

```
principal [flags] [options] key-type base64-key [comment]
```

The verifier admits an entry only when all of the following hold, and reports the
file as malformed otherwise (`docs/verify_requirements.py:parse_allowed_signers`):

- the principal matches `[A-Za-z0-9@._-]+` and is exactly the value of
  `decision.signer` in `docs/requirements/approval.json`;
- the key type is one of `ssh-ed25519`, `ssh-rsa`,
  `ecdsa-sha2-nistp256/384/512` and the key material decodes from base64;
- the entry binds `namespaces="zarc-requirements-approval"`, which is the
  namespace `ssh-keygen -Y verify -n` is asked to check. An entry without it
  binds nothing here.

Blank lines and `#` comments are documentation. A file of comments only is a valid
anchor that admits zero keys: an `APPROVED` record then fails closed with
"admits no key", and the anchor state is reported as `EMPTY`, never as `PASS`.

## Anchor states

`anchor_state()` classifies the run so that a missing anchor can never be read as
a skipped check or a pass:

| State | Meaning | Effect on an `APPROVED` record |
| --- | --- | --- |
| `NOT RUN` | no file for this exact revision, or it cannot be read | the signature check is reported NOT RUN; the verdict is refused, not granted |
| `EMPTY` | file present, zero admitted keys | fails with "admits no key for namespace ..." |
| `PRESENT` | at least one admitted key | `ssh-keygen -Y verify` decides; only exit status 0 passes |

## How a key gets admitted

A key becomes trusted only by a repository change, so the trust decision is
reviewed, attributable and reversible like every other governance record:

1. The signer generates their own key pair and never commits or transmits the
   private half. Test keys belong under `build/` and are never admitted here.
2. The code owner opens a change that adds one line to
   `.github/allowed-signers/<BASELINE>` containing the public key, the principal
   the signer will name in `decision.signer`, and
   `namespaces="zarc-requirements-approval"`.
3. The change states which human and which authority the principal identifies,
   and is reviewed and merged by the normal branch-protection route. Adding an
   admitted key is a governance act; it is not something an automation run or a
   delegated agent may do on its own.
4. Only then can the approval be produced:
   `python -m engineering governance baseline-approval sign --key <private-key>
   --signer <principal> --scope "<scope actually approved>"`, which signs the
   canonical decision bytes with `ssh-keygen -Y sign -n zarc-requirements-approval`,
   verifies the result against the anchor before writing anything, and refuses
   otherwise. `freeze` then requires the full verifier to pass.

Removing a line here revokes that key for future verifications of this revision.

## Not a substitute for the file

The protected CI variable `ZARC_REQUIREMENTS_ALLOWED_SIGNERS`, and the
`--allowed-signers` flag, supply an anchor out of band for one run. They prove
that a signature was made by a key the *operator of that run* trusts; they do not
prove that the repository, or any human code owner, admitted that key. A baseline
whose anchor is only ever supplied out of band is still self-authorizing on
nothing, which is why `verify_freeze_readiness` keeps
`.github/allowed-signers/<BASELINE>` as the recorded readiness item.
