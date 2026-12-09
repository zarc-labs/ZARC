# Alpha work-package planning inputs

Candidate MAN.3 (#368) implementation for the 18 alpha work packages in `docs/design/engineering-services/work-packages.md`, distinct from the 50 technology packages in #408. The proposed dependency graph and A/B/C roles in the tool must be reviewed by the coordinator. They are final scoped verification dependencies, not prohibitions on independent preliminary implementation.

Owners supply actual names or accountable role assignments, planned start and target dates, estimated effort in whole hours, status and retained evidence digests. Null denotes unavailable input. The report flags missing inputs, expired targets, prerequisite evidence and proposed schedule overlaps; an evidence digest is a reference, not proof of authenticity or closure. No costs, dates, staffing or approvals are invented. The external physical and independent packages remain held; #318 and #319 require actual authorized participants and schedules.

The input is JSON with `revision` (exact 40-hex commit), `register_sha256` (SHA-256 of exact register bytes), and `packages` (list of records). Each record has integer `wp`, string or null `owner`, ISO dates or null `start` and `target`, nonnegative integer or null `effort_hours`, `state` (NOT STARTED, IN PROGRESS, IMPLEMENTED NOT RUN, VERIFIED SCOPED, BLOCKED), and 64-hex digest or null `evidence`. An empty list produces a truthful unplanned worklist. Run from the repository root:

```sh
python -m engineering.tooling.governance.project_work_plan --register docs/design/engineering-services/work-packages.md --plan plan.json --revision ACTUAL_40_HEX_COMMIT --as-of YYYY-MM-DD --output project-work-plan.json
```

Proposed weekly review: A/B/C owners update actual effort, target changes, blockers and evidence references; C reviews dependencies and escalates overdue or externally blocked items to the owner, recording decisions with dates and rationale in #406 or the relevant issue. The tool does not authorize schedule changes or confirm actual expenditure. A separate budget, resource baseline and owner-approved milestone dates are still required. Exit 1 indicates at least one hold; acceptance stays NOT RUN. The tool will not overwrite an existing output. Scoped regression: `python -m unittest discover -s tests -p test_project_work_plan.py`.
