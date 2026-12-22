# ARC-028 - Architecture finalization work package and status register

Status: draft. This register records the state of the AF-01..AF-15 finalization
activities against the evidence held in this repository. It does not approve the
architecture, does not disposition change requests, and does not assert acceptance.
Acceptance is NOT RUN.

## 1. Purpose and rules

The AF-01..AF-15 work package closes the draft architecture package into a
candidate baseline. Earlier summaries of this package used completed-tense
wording ("all reviewed", "all dispositioned", "finalized", "approval recorded")
that the evidence does not support. This register is the authoritative status
record and removes that ambiguity.

1. An activity is **MET** only when its evidence exists in this repository and is
   reproducible at a named commit. A green check on an unrelated branch is not
   evidence for a candidate commit.
2. Candidate technical review, owner disposition and independent review are distinct. AI-assisted records are review inputs, not independent review. The internal role review in
   [review-record.md](review-record.md) is neither independent nor an approval.
3. A change request is not dispositioned by this package. Disposition belongs to
   the requirements owner; only an approved normative amendment changes the active SRS and
   requires a new baseline revision under ZARC-R3-GV-07. Clarification,
   rejection or deferral can be recorded without changing the SRS.
4. A merge is not approval. CI success is not approval. A generated but unsigned
   review pack is not a review.
5. Closing AF-04, AF-06, AF-09 or AF-11 changes architecture content. AF-14 must
   therefore be evaluated on the commit that includes those changes, not on an
   earlier commit.
6. AF-01..AF-14 are architecture-team activities. AF-15 is the independent gate
   that validates their result. Team-level completion is never recorded as
   independent approval.

## 2. State definitions

| State | Meaning |
| --- | --- |
| MET | Evidence exists in this repository, is reproducible, and covers the stated outcome at a named commit. |
| PARTIAL | A mechanical or structural check exists, but independent judgement or content required by the activity is outstanding. |
| NOT MET | The evidence is absent, unmerged, or contradicts the claimed outcome. |
| BLOCKED | The activity depends on a decision or owner outside this package and cannot be closed here. |

## 3. Finalization register

| AF | Activity | Required outcome | Evidence in repository | Reproduce | State | Blocking dependency |
| --- | --- | --- | --- | --- | --- | --- |
| AF-01 | Complete semantic requirement audit | 382 requirements and 46 clauses individually reviewed; independent disposition before approval | review/requirements-*.csv and clause-review.csv: 428 AI-assisted candidate records | `python -m engineering.tooling.verification.verify_requirement_review` and `python -m engineering.tooling.architecture.verify_clause_review` | PARTIAL | Authorized disposition of findings and independent review |
| AF-02 | Review component responsibilities | 30 reviewed component responsibilities and capability consistency; delegated behaviour recorded explicitly per component | review/boundary-review.md; corrected CAP-19 and CAP-23 declarations; `Implementation_Status`/`Delegation_Qualifier` columns in components.csv with CMP-004 recorded EXTERNAL_DELEGATED | `python -m engineering.tooling.architecture.verify_architecture` and `python -m engineering.tooling.architecture.verify_component_delegation` | PARTIAL | Owner confirmation of candidate responsibilities; 29 of 30 components still carry NOT_ASSESSED |
| AF-03 | Review interface boundaries | 28 reviewed interface boundaries and sufficient architecture-level contract choices | review/boundary-review.md; corrected interface authority and anchors | `python -m engineering.tooling.architecture.verify_architecture` | PARTIAL | Resolve architecture-blocking schema/protocol/authority choices; detailed ICD work remains planned |
| AF-04 | Resolve existing change requests | 17 authorized dispositions, with normative changes rebaselined if required | 24-change-requests.md; review/README.md contains candidate recommendations for all 17; all remain Proposed | `python -m engineering.tooling.architecture.verify_architecture` | BLOCKED | Requirements and architecture owners decide; only normative amendment requires SRS revision |
| AF-05 | Review architectural decisions | 20 ADRs reviewed and decisions confirmed | review/decision-risk-review.md; ADR-0014 anchor corrected | `python -m engineering.tooling.architecture.verify_architecture` | PARTIAL | Owner disposition and independent review |
| AF-06 | Finalize virtual-first architecture | Provider, wiring, time, fidelity and authority contracts established | 14-simulation-twin.md and ARC-022; clock experiment #329 and integration #340 merged | `python -m engineering.tooling.architecture.verify_architecture` | PARTIAL | Resolve remaining provider contract and synchronized data-exchange limitations; approve boundaries |
| AF-07 | Review non-functional architecture | Budget allocations, credible feasibility and physical verification plan with residual risks accepted | 20-nfr-allocation.md; ARC-022 development feasibility; RISK-001/002 physical measurement open | `python -m engineering.tooling.architecture.verify_architecture` | PARTIAL | Owner disposition of pre-freeze feasibility; FE-004..006 are later physical gates, not silently waived |
| AF-08 | Review safety and cybersecurity | Authority, isolation and failure boundaries reviewed as concepts without certification claim | 12-safety.md, 13-security.md; corrected scope/qualification language; candidate risk review | `python -m engineering.tooling.architecture.verify_architecture` | PARTIAL | Confirm allocation, safety/security evidence boundary and authorized risk/CR disposition |
| AF-09 | Review implementation alignment | Reconcile implementation and architecture changes without conflating acceptance | ARC-022 addendum; merged development increments #320–#332 and integration #340; active requirements revision #347 | `python -m engineering.tooling.architecture.verify_architecture` | PARTIAL | Finalize implementation alignment on exact candidate; future feature work need not all be complete before architecture approval |
| AF-10 | Review technology and licensing | Pinned technology selection and scoped dependency obligations reviewed | 25-dependencies-licensing.md; corrected MPL-2.0 VSS and OpenSSL dependency; remaining DEP-003/008/022/026/027 | `python -m engineering.tooling.architecture.verify_architecture` | PARTIAL | Qualified distribution/licence review and disposition of open mandatory dependencies |
| AF-11 | Update architecture feasibility | Actual development evidence recorded with precise revision, configuration and limitations | 22-feasibility.md addendum links native, simulation, exchange and candidate alpha CI runs | `python -m engineering.tooling.architecture.verify_architecture` | PARTIAL | Review scope-specific feasibility on the final candidate; later physical acceptance remains separate |
| AF-12 | Review architecture risks | 23 risk records reviewed and residual architecture blockers dispositioned | review/decision-risk-review.md contains 23 candidate risk assessments | `python -m engineering.tooling.architecture.verify_architecture` | PARTIAL | Risk owners accept or mitigate with evidence; independent review |
| AF-13 | Regenerate architecture views | Machine registers and views consistent with final candidate | 24 Mermaid/SVG pairs; corrected capability and interface registers | `python -m engineering.tooling.architecture.verify_architecture` | PARTIAL | Regenerate and inspect affected views after owner decisions and final contract changes |
| AF-14 | Run final architecture verification | Passing applicable CI on the exact final candidate | Parallel review PR checks; consolidated candidate is not yet a final approved revision | `python -m engineering.tooling.architecture.verify_architecture` | NOT MET | Complete architecture blockers and verify exact final commit |
| AF-15 | Independent architecture approval | Named independent reviewer verdict and immutable approved baseline | review-record.md and unsigned independent-review inputs; 3.0.0-draft.1 remains | `python -m engineering.tooling.architecture.verify_architecture` | BLOCKED | Authorized human approval and signature under ZARC-VER-022 |

## 4. Contradictions this register resolves

1. **AF-01 and AF-04 are compatible when no normative amendment is approved.** An approved normative amendment requires the separate SRS change-control process and a renewed audit of the affected scope. Owner disposition of architecture findings alone does not rewrite the active SRS.
2. **AF-15 is downstream of AF-14.** No immutable architecture tag may be created
   until an independent reviewer records a verdict. Until then the identity stays
   `3.0.0-draft.1`.
3. **AF-14 follows AF-11, not the other way round.** A candidate commit that does
   not yet contain the measured results cannot be the final verification target.
4. **AF-13 before content freeze is stale by construction.** Views regenerated
   before AF-06 and AF-09 close do not represent the final package.

5. **ARC-029 and ARC-030 are content, not a finalization verdict.** They do not disposition a CR, close AF-04 or substitute for AF-15.

## 5. Integrated development increments

The following candidate increments are assessed in ARC-022 and integrated into main through #329 and #340. Individual branch results are not final candidate evidence. The active terminology revision #347 and prototype plan correction #346 are also merged. Source integration is complete for these increments, but architectural boundaries and acceptance remain open.

- #326 alpha native core: typed contract, lifecycle, resources and bounded observations.
- #327 alpha engineering services: composition, change plan, advisory policy and recovery.
- #328 alpha implementation assessment and detailed-design worklists.
- #329 SIL Kit coordinated time driving a native Renode H743ZI clock.
- #330 native CAN FD contract binding and diagnostic/resource observations.
- #331 four-ECU live automotive telemetry and stream evidence.
- #332 detached signed evidence and verified candidate update admission.

These are the source material for AF-06, AF-09 and AF-11. They are development evidence only; final alignment is evaluated on the exact candidate.

## 6. Exit rule

1. Resolve architecture-blocking AF-01..AF-13 findings and record authorized residual-risk dispositions at one commit. Later profile acceptance, physical experiments and commercial pilots remain separate; do not make post-approval physical experiments a circular prerequisite.
2. That commit is named as the candidate commit and CI is run on it; AF-14 is
   evaluated there and nowhere else.
3. An independent reviewer with a recorded independence declaration reviews the
   candidate and records a verdict in [review-record.md](review-record.md); AF-15
   is evaluated on that verdict.
4. Only then is an immutable architecture tag created and the freeze checklist
   signed.

Until steps 1-4 complete, the architecture baseline is `3.0.0-draft.1`, the
requirements acceptance state is NOT RUN, and no item in this register may be
quoted as approval, certification or acceptance.
