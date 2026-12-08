# DD-010 — Architecture review and implementation readiness

Status: Maintainer approval recorded; formal independent review and release readiness remain outstanding. Readiness statement for the H0 increment only.

Reviewed source: `73ff514c03e1590d2449a8dddcc411dbf565546c` (2026-12-08); see the [maintainer decision](../../architecture/5.0.0/baseline.json).

## 1. Current status

| Item | Status | Evidence |
| --- | --- | --- |
| Requirements 5.0.0 | Maintainer decision recorded; formal signature pending | `docs/requirements/5.0.0/` |
| System architecture | Draft `5.0.0-draft.1`; internal review complete; independent review NOT performed | `docs/architecture/5.0.0/review-record.md` |
| Software architecture | Draft; same review status | architecture package |
| H0 detailed design | Maintainer decision recorded for DD-001..DD-010; formal review pending | this directory |
| H0 prototype | Integrated candidate; historical synthetic feasibility run on PR #316 and subsequent development CI | [Prototype CI at 97b58f5](https://github.com/zarc-labs/ZARC/actions/runs/47427465575) |
| Requirement acceptance | NOT RUN | requirements register |
| Independent reviewer named | No | review record §4 |
| LAB hardware admission | Not approved | DD-009 |

The outstanding independent architecture review remains the principal blocker. Nothing
in this package substitutes for it.

## 2. Prototype preparation checklist

| # | Item | State | Note |
| --- | --- | --- | --- |
| 1 | Architecture review assigned and findings dispositioned | OPEN | independent reviewer not named |
| 2 | H0 scope mapped to design and verification | DONE | DD-006 covers all 15 requirements |
| 3 | Technology selection confirmed | DONE for H0 | Python 3.10+ stdlib, JSON schemas; open for LAB |
| 4 | Detailed software design | DONE (draft) | DD-002 |
| 5 | ICDs for interfaces actually used | DONE (draft) | DD-004 |
| 6 | Data model | DONE (draft) | DD-003 |
| 7 | Synthetic fixture and expected inventory | CANDIDATE PRESENT | DD-005; fixture and same-author expected results integrated; independent review pending |
| 8 | Verification specification | DONE (draft) | DD-007 |
| 9 | CI, quality gates and traceability checks | INTEGRATED | DD-008; workflow and candidate tests exist |
| 10 | Architecture approval recorded | OPEN | blocked on item 1 |

Readiness: **conditionally ready for controlled H0 feasibility execution; not ready
for LAB and not ready for any release claim.**

## 3. Historical H0 development execution

The following observations refer to PR #316 at `97b58f50fc0a8017dc0d5674f4fa29441b4fdab1`, a historical development revision. CI passed; the fixture and expected results share an author. Later CI exercises OS-enforced read-only mounts and network isolation on scoped synthetic inputs; see the verification record. This does not establish independent acceptance.

- The ten H0 functions can be implemented offline with no third-party dependency.
- A synthetic workspace can be inspected against a separately authored, same-author oracle
  without changing source bytes (H0-01, synthetic).
- Digest, missing-data, schema-major and revision conflicts can be refused with stable
  codes (H0-02).
- A declared change can be traced to affected, unaffected and unresolved items while
  preserving identity and source verdicts (H0-03).
- Role-based disclosure can withhold a protected field and keep a permitted denial
  record (H0-04).
- A portable package can be generated and verified offline, with tampering refused
  (package tests, `verify-package`).

These are feasibility observations on a synthetic fixture. They are not product
verification.

## 4. What the H0 execution does not support

- No claim about real supplier formats, scale, concurrency or performance.
- No embedded runtime, Zephyr, codec or timing result.
- No independent verification, recipient acceptance or H1 handoff.
- No satisfaction of the active requirement acceptance state.
- No conclusion about commercial benefit relative to existing tools.

## 5. Open decisions

| ID | Decision | Owner | Needed by |
| --- | --- | --- | --- |
| OD-1 | Independent architecture reviewer and disposition of findings | Architecture owner | before LAB or any release |
| OD-2 | Confirm host matrix and minimum Python for product use | Tooling owner | H1 planning |
| OD-3 | Confirm schema language and long-term compatibility policy | Architecture owner | H1 planning |
| OD-4 | H1 recipient format and interface details | Architecture owner | H1 planning |
| OD-5 | Laboratory hardware, licences and measurement plan | Programme owner | after architecture approval |
| OD-6 | Whether H0 becomes a supported tool or remains a feasibility instrument | Programme owner | after review |

## 6. Recommendation

1. Review integrated DD-001..DD-010 and H0 implementation; do not promote them to a release without approval.
2. Name an independent reviewer for the architecture and record an independence
   statement.
3. Treat the H0 results as evidence that the approach is implementable offline, not as
   acceptance.
4. Defer all LAB procurement and implementation until items 1 and 10 close.
5. Keep the package format versioned; expect change after review and re-run the full
   suite and demo when it changes.

## 7. Sign-off block

| Role | Name | Decision | Date |
| --- | --- | --- | --- |
| Author | prototype engineering | submitted for review | 2026-12-04 |
| Architecture reviewer | — | NOT PERFORMED | — |
| Quality owner | — | NOT RECORDED | — |
| Programme owner | — | NOT RECORDED | — |

An unsigned formal sign-off block is intentional. The separate maintainer decision does not supply independent approval.
