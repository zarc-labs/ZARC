# Candidate verification, qualification and validation plan

Status: review input, not approved execution authorization. Requirements approval PENDING; product acceptance NOT RUN.

Generate the [validation and verification worklists](review/README.md) from the active needs, requirements, clauses and architecture allocation. All 54 needs are traced to requirement IDs; all 380 requirements and 46 clauses retain their own acceptance criteria and applicable scope. Clause plan rows repeat the parent gate and profile as inherited context and label that basis in `planning_basis`; they are not clause-specific qualification plans. Linkage is structural only; confirm adequacy with actual stakeholders. Existing H0 and candidate implementation links are not qualification verdicts.

## Execution stages

| Stage | Entry | Method and expected observations | Exit |
| --- | --- | --- | --- |
| Requirements review | Active revision and named owner | Inspect need sources, allocation, ambiguity, feasibility, scope and criteria; resolve proposed changes | Authorized requirements decision |
| Software unit verification | Reviewed software scope and test design | Normal, refusal, boundary and failure cases; coverage and justified exclusions; record exact code/test revision | Scoped development results reviewed; no implied product acceptance |
| Software/system integration | Reviewed component/interface contract and configuration | Native host, SIL and where allocated target tests; check interface identity, valid/invalid inputs, lifecycle, time and failure mapping | Actual per-interface observations and limitations; unsupported cases explicit |
| Software/system qualification | Approved scope, independent expected results and admitted environment | Execute applicable requirement and scoped clause criteria; separately label physical, HIL, SIL and host results; retain deviations | Named reviewer decision for exact scope |
| Stakeholder validation | Authorized stakeholder and operational configuration | Evaluate representative workflow, outcomes and constraints; compare agreed baseline, include negative and unavailable results | Stakeholder confirmation or rejection, separate recipient decision |

For each selected requirement record the exact input revision, profile, allocation, method, test ID, expected result and independent author, configuration, tool versions, raw results, uncertainty, source verdict, deviations and reviewer/recipient decision. No parent result automatically satisfies a clause. For non-applicable scope retain approved rationale; unresolved scope blocks an applicable claim.

H0 remains synthetic development. H1 requires independent participant and lawful input/export approval (#319). Physical FE-004..006 require DD-009 and the [correlation plan](review/physical-correlation.md), agreed instruments/tolerances and actual measurements. Safety and cybersecurity work products require product item definition, selected profile, accountable domain owners and qualified independent review; see ARC-012/013 and #374. No automatic qualification or certification.

Validation worklist records each need and linked requirements. Before execution, record stakeholder source, elicitation method, participant/owner, environment, representative task, agreed success criterion and approval. For commercial outcomes use lawful matched workflows and independently recorded measured results; no invented customer participation or cost savings.
