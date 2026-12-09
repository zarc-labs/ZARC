# Independent review — reviewer declaration and verdict instrument

Status: **TEMPLATE — UNSIGNED.** This is the concrete instrument required to execute
ZARC-VER-022 / ARC-027 F14. It is intentionally unsigned and records no verdict. An owner
"acceptance" cannot fill this form (the owner is not independent); only a named,
conflict-free human reviewer can. Until it is completed and signed, the architecture
remains `5.0.0-draft.1` and independent review is **NOT RECORDED**.

Reference: [review-record.md](../review-record.md) §4, §10, §11; [ARC-027](../27-readiness.md) F14.

## 1. Reviewed identity (fill from the exact candidate revision)

| Field | Value |
| --- | --- |
| Commit (40-hex) | `______________________________` |
| Tree | `______________________________` |
| Requirements manifest SHA-256 | `______` (expected `72ea4672c84f8688f2f7c7b7f855c50103927669f895f1a7f57a100fea2c47e4`) |
| Architecture identity | `5.0.0-draft.1` |
| Reviewed scope | full package ARC-001..ARC-030 + registers + 24 views + `build/realization/` |
| Review date | `____-__-__` |

## 2. Reviewer identity and competence

| Field | Value |
| --- | --- |
| Name | `____________________` |
| Organization | `____________________` |
| Domain competence (automotive SW / safety / verification) | `____________________` |
| Qualification / basis for competence | `____________________` |

## 3. Independence and conflict-of-interest declaration

Check all that apply; any unchecked independence condition blocks a valid verdict.

- [ ] I was not an author, maintainer, or paid contributor to this architecture package.
- [ ] I have no financial, reporting, or personal relationship with the project owner or team.
- [ ] I did not generate or direct the AI-assisted self-review (RF-001..RF-020) recorded internally.
- [ ] My assessment is not conditioned on a particular outcome.
- [ ] Declared conflicts (write "none" or list): `______________________________________`

## 4. Perspective findings (11 stakeholder perspectives, S1–S11 from ARC-003)

For each, record findings and the authorized disposition. Reference internal RF-xxx where applicable.

| Perspective | Concern | Findings | Severity (Blocker/Major/Minor/Obs) | Disposition |
| --- | --- | --- | --- | --- |
| S1 OEM/recipient | acceptance, cost/benefit | `______` | `____` | `______` |
| S2 Tier supplier | handoff, licence | `______` | `____` | `______` |
| S3 Platform provider | support matrix | `______` | `____` | `______` |
| S4 Safety engineer | ASIL-ready boundaries | `______` | `____` | `______` |
| S5 Security engineer | attestation, monitoring | `______` | `____` | `______` |
| S6 Verification/assessor | trace, evidence | `______` | `____` | `______` |
| S7 Programme manager | gates, risk | `______` | `____` | `______` |
| S8 Application developer | host/onboarding | `______` | `____` | `______` |
| S9 Regulator/standards | conformance claims | `______` | `____` | `______` |
| S10 Operations/maintenance | repair, update | `______` | `____` | `______` |
| S11 Legal/commercial | licence, pilots | `______` | `____` | `______` |

## 5. Blocking findings and CR disposition confirmation

- Architecture-blocking CRs to confirm resolved or bounded (CR-001/002/003/004/005/007/008/009/012/015/016/017): `______`
- Any Blocker-severity finding open? **Yes / No** — if Yes, no approval may issue.

## 6. Verdict

Select exactly one.

- [ ] **APPROVED** for freeze at the identity in §1 (no open Blocker; Majors fixed or accepted with rationale).
- [ ] **APPROVED WITH CONDITIONS** — list conditions and re-review trigger: `______________`
- [ ] **CHANGES REQUESTED** — findings must be dispositioned and the gate re-run.
- [ ] **REJECTED** — rationale: `______________`

## 7. Signature

| Field | Value |
| --- | --- |
| Reviewer signature | `____________________` |
| Method (PGP/SSH signed) | key fingerprint `______` |
| Signed at | `____-__-__T__:__:__Z` |

## 8. Post-conditions when a valid verdict exists

1. Record the verdict and signed evidence reference back into [review-record.md](../review-record.md) §4 and `27-readiness.md` F14.
2. Update `baseline.json` `maintainer_approval.independent_review` from `NOT RECORDED` to the signed verdict with reviewer identity and commit.
3. Only then may ARC-027 F1/F15 freeze and an immutable tag be applied by the accountable owner.
4. Profile acceptance and conformance (L7) remain separate and are decided by the accredited path in [physical-hil-conformance-campaign](../../../verification/physical-hil-conformance-campaign.md).

> This template records the requirements for a valid independent verdict. It grants no
> approval by itself. A completed, signed copy by a qualified independent reviewer is the
> evidence; a placeholder, an owner attestation, or an AI-authored entry is not admissible.
