# Candidate verification, qualification and validation plan


Commit pin: 6c2d3dd931f6160e37ef81b81891b6733bc3f0a7
Status: review input, not approved execution authorization. Requirements approval PENDING; product acceptance NOT RUN.

Generate the [validation and verification worklists](review/README.md) from the active needs, requirements, clauses and architecture allocation. All 54 needs are traced to requirement IDs; all 382 requirements and 46 clauses retain their own acceptance criteria and applicable scope. Clause rows show the parent gate and profile as inherited planning context in `planning_basis`. They keep their own criterion, scope, method and architecture allocation. Linkage is structural only; confirm adequacy with actual stakeholders. Existing H0 and candidate implementation links are not qualification verdicts.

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


## Controller placement and resource allocation

Bind placement evidence to the exact admitted topology, source revision,
deployed artifact and target controller identity. Keep the approved resource
and timing budgets with their units and execution conditions. Record the
observed controller assignment, resource use and timing under the selected
workload, with raw results, uncertainty and independent disposition. Where a
placement relies on cross-controller transport or shared resource arbitration,
record the observed behavior for that configuration and the selected failure
cases.

The resolver and worklist establish declared placement and planning context.
Actual controller placement, approved budgets and measured consumption
remain separate evidence for each qualified configuration.
