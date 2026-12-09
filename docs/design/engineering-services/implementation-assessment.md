# Technical implementation assessment

The existing implementation register and unit execution reconciler are the source
of the generated assessment. The controlled assessment records are in
`implementation-assessments.json`. Each record identifies the exact requirement
and acceptance text, candidate link, reviewed file identities, reviewed base,
technical disposition, finding and review method. Technical review records describe their inspected scope and limitations; they are not independent approvals or complete requirement acceptance.

Run from a clean checkout after the existing unit execution command:

```sh
python -m engineering.tooling.pipeline.assess_implementation --execution build/coverage/test-execution.json --out build/coverage/implementation-assessment
```

The report contains 426 rows, explicit review status, exact-revision unit
outcomes, design/source/test references and next actions. Unreviewed and
stale records remain open. A changed requirement, acceptance criterion,
candidate link, allocation (including scope, gate, component, interfaces, ADRs and verification strategy) or reviewed file identity invalidates the affected review. Schema version 2 records the allocation snapshot separately from the original source review base. The report also checks all secondary interface-catalog anchors against their recorded reasons; unreviewed drift fails generation.
The optional `--require-complete` flag fails when reviews remain pending; it
does not establish product acceptance. The development workflow generates
the report without this flag during the staged assessment.

Generated files include the technical assessment JSON, traceability CSV,
open acceptance worklist, 30 component design worklists, 28 interface design
worklists and a summary report. These worklists are not completed detailed
designs or approved ICDs. Each requires actual engineering decisions, review
and relevant verification. No parent assessment is inherited by a clause.
The independent and physical evidence gates remain unchanged.

The normal verification workflow also generates `build/coverage/implementation-register/bidirectional-trace.json`. The index maps controlled needs, requirements, independently scoped clauses, architecture allocations, candidate designs, source and test paths, test selectors and reserved verification identifiers in both directions. Missing candidate links and selectors remain explicit; test execution and acceptance are not inferred from links. This complements rather than replaces the technical assessment and exact-revision execution reports.

Candidate links name the workflow that once defined their non-unit evidence. Every one of those workflows is absent from the current tree, so the controlled link register records each path in `withdrawn_workflows` with the commit that removed it. A candidate workflow must either resolve to a tracked file in this revision or appear in that set: an undeclared absence fails generation, and so does a declaration for a file that exists again. A withdrawn reference is kept as a recorded anchor and nothing more — the bidirectional trace marks it `SELECTOR UNRESOLVED`, the deep trace lists it under `withdrawn_workflow_references` instead of `artifact_git_blobs`, and no report counts it as a linkage form or as executed evidence. Restoring a workflow means deleting its entry from `withdrawn_workflows` in the same change.

The register also derives `deep-obligation-trace.json` for every controlled
requirement and clause. It binds architecture capability/subsystem,
disposition, evidence plan, exact tracked artifact blobs, technical review
state and explicit open-point codes to the current source revision. Reverse
indexes support change impact by artifact, ADR, capability, subsystem,
scope, parent context and gap. Clause PLAN- identifiers are derived
engineering work items, not additions to the frozen verification register.
They never inherit parent test execution or acceptance. The existing
unit selectors are reconciled by the unit execution report independently
of native workflow anchors. The normal verification workflow joins exact-revision unit outcomes via the
existing completion reconciler. Native workflow execution is still separate.
The register-only workflow explicitly reports execution not joined. Neither
authorizes acceptance. Open points remain visible until actually resolved.
