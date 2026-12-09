# Engineering Platform Alpha — controlled implementation worklists

Architecture 5.0.0-draft.1 remains a draft. The active 5.0.0 requirements revision is pending approval.
Run the independent review generator first, then:

```sh
python -m engineering.pipeline.generate_implementation_register --out build/alpha-register
```

The generated JSON and CSV include all 380 requirements and 46 clauses,
30 component worklists and 28 ICD worklists. Candidate links identify selected H0, engineering services, native runtime and virtual scenario implementations.
They do not assign a PASS, calculate a misleading implementation percentage,
or inherit clause closure from parent requirements. All unassessed rows
remain visible. The exact acceptance text and allocation are carried forward
unchanged. Accountable engineering review must evaluate source, tests and
actual evidence against each row; a link alone is not a review.

The [work package register](work-packages.md) records dependency order and
exit criteria. The [core design increment](native-core.md) and
[engineering services design](engineering-control.md) are
candidate design inputs, not approved interface specifications. The generator does not treat a design or implementation link as verified until actual review and evidence are recorded.

## Candidate implementation links

The [candidate implementation links](candidate-implementation-links.json) identify specific partial functions and tests outside the original H0 scope, including native core, configuration, policy, signed update and simulation. The implementation register validates tracked source, design, test and workflow references. A link is not a full requirement assessment; each link records its remaining obligations. Do not infer clause completion from parent links or treat a workflow reference as an executed result. Issue #378 tracks the outstanding complete assessment and revision-bound test trace.

## Development authorization

Development authorization and review decisions are governed by the [architecture review record](../../architecture/5.0.0/review-record.md) and [coordination issue](https://github.com/zarc-labs/ZARC/issues/406). Development authorization does not constitute a completed or independently verified ICD, design worklist, implementation or product acceptance verdict. All requirement-specific verification and change-control obligations remain in force.
