# First delivery plan

The [3.0.0 register](../requirements/requirements.csv) and [pending approval record](../requirements/approval.json) control scope and acceptance. The [3.0.0 architecture package](../architecture/README.md) records the design context and traceability. This page outlines the first implementation slice. It does not allocate unresolved product, hardware, or partner decisions.

## H0 local input check

Implement a local workflow for the synthetic inventory described in SRS §4.3. The supplier’s input stays read-only. Track the source identity, schema version, and permissions separately from the facts extracted from it.

| Acceptance case | First implementation target |
| --- | --- |
| H0-01 | Inspect a permitted local fixture with the source read-only and the network blocked. Match the independent expected inventory and confirm unchanged source bytes. |
| H0-02 | Exercise a digest mismatch, missing required data, incompatible schema, conflicting revisions, and an unknown optional value. Confirm the declared refusal or reporting behavior. |
| H0-03 | Apply one controlled change. Identify affected, unaffected, and unresolved evidence without changing source verdicts or admitting unresolved claims. |
| H0-04 | Exercise permitted and denied synthetic views. Confirm that the denied view discloses no protected fields and records the denial at the permitted visibility. |

Before implementation, record the exact schema, fixture and oracle identities, permission rules, host, deciding limits, and coverage against every applicable H0 requirement and clause. The acceptance cases above are the starting coverage from the SRS.

## H1 independent handoff

Begin after the H0 scope is reviewed. Select an authorized supplier export, a recipient that can independently record its decision, the pinned exchange contract, and an equivalent native task for cost comparison. Exercise evidence invalidation, scoped reuse, tool substitution, and exit. Require actual participant decisions before claiming an independent handoff or benefit.

## Later profiles

The stable specification, embedded lab, deployment, portfolio and formal-recognition scopes have their own acceptance gates. Admit each selected configuration or profile through the scope and evidence decisions in the [SRS](../requirements/software-requirements.pdf).
