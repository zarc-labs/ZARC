# Engineering Platform Alpha — controlled implementation worklists

Architecture 5.0.0-draft.1 remains a draft. The active 5.0.0 requirements revision is pending approval.
Run the independent review generator first, then:

```sh
python tools/generate_implementation_register.py --out build/alpha-register
```

The generated JSON and CSV include all 380 requirements and 46 clauses,
30 component worklists and 28 ICD worklists. Candidate links use only the
existing H0 design register and explicitly named virtual scenario context.
They do not assign a PASS, calculate a misleading implementation percentage,
or inherit clause closure from parent requirements. All unassessed rows
remain visible. The exact acceptance text and allocation are carried forward
unchanged. Accountable engineering review must evaluate source, tests and
actual evidence against each row; a link alone is not a review.

The [work package register](work-packages.md) records dependency order and
exit criteria. The [core design increment](native-core.md) and
[engineering services design](engineering-control.md) are
candidate design inputs, not approved interface specifications. These relate
to separate implementation PRs #326/#327; the generator does not treat them
as merged or verified until actual review and evidence are recorded.

## Candidate implementation links

The [candidate implementation links](candidate-implementation-links.json) identify specific partial functions and tests outside the original H0 scope, including native core, configuration, policy, signed update and simulation. The implementation register validates tracked source, design, test and workflow references. A link is not a full requirement assessment; each link records its remaining obligations. Do not infer clause completion from parent links or treat a workflow reference as an executed result. Issue #378 tracks the outstanding complete assessment and revision-bound test trace.

## Development authorization

The user's 2026-12-07 detailed-design and implementation approval and reported review decisions are recorded in the [architecture review record](../../architecture/5.0.0/review-record.md). This authorizes continued software-only development, not a completed or independently verified ICD, design worklist, implementation or product acceptance verdict. All requirement-specific verification and change-control obligations remain in force.
