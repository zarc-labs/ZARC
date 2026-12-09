# Independent architecture review preparation

Development merge does not approve the architecture. Issue #318 is the authority
checklist. Run the existing requirements and architecture verifiers and then:

```sh
python -m engineering.pipeline.generate_independent_review_pack --out build/independent-review
```

The generated JSON and CSV contain every one of the 380 requirements and 46
clauses with the active source text, acceptance criterion and current draft
allocation. JSON also includes all 30 deliverables, ADRs, views, risks, change
requests, prior internal findings, exact commit and file digests. All review
fields are blank or NOT REVIEWED; this is a reproducible work list, not a
reviewer's conclusions. The reviewer must record competence, independence,
conflicts, findings, rationale, evidence and an authentic decision. No code
automatically marks the architecture approved.

## Physical correlation preparation

The [candidate correlation plan](physical-correlation.md) is a review input,
not authorization for LAB procurement or execution. Issue #319 remains open
for the independently authorized recipient H1 exercise.

## Stakeholder linkage and qualification planning

Run `python -m engineering requirements generate-validation-plan --out build/validation-plan`. The output directory must lie under `build/`, and the tool refuses to overwrite an existing record, so a rerun takes a new snapshot directory. The generated need-validation.csv reports structural linkage for every stakeholder need; qualification-plan.csv retains the separate acceptance criteria and scope of every requirement and clause. Clause rows keep the parent gate and profile and state in `planning_basis` that this is inherited context, not independent clause planning. These are worklists, not stakeholder confirmation or test results. See the [candidate qualification and validation plan](../qualification-plan.md).
