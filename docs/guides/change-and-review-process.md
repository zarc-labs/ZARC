# Change, problem and review process

Status: candidate procedure for development; approval and reviewer assignments are outstanding. Applies to every tracked path and to all source, configuration, design, test and publication changes.

## Problem resolution

Record a GitHub issue with affected revision, configuration, observed behavior, expected requirement or criterion, reproduction or evidence, severity, accountable role, impact and limitations. Severity P0 blocks a relevant gate (incorrect authority, requirement, integrity, unsafe or unsupported claim); P1 is significant consistency, traceability or verification risk; P2 is improvement. Urgency and safety relevance are separate; report suspected vulnerabilities privately through SECURITY.md. Triage at weekly review and on material failures.

States: open → investigated → corrective change → verified → closed. Record root cause (not only symptom), affected requirements and tests, alternatives, corrective PR, exact candidate and actual result. Close only when exit criteria are satisfied and limitations recorded; reopen on recurrence. Historical candidate results are not transferred to another configuration.

Outstanding historical review follow-ups:
- ZARC-VER-017 matched lawful benchmark and prior #186 repeat-effort evidence: #319 and #371; no current comparative claim.
- Observation-loss-to-runtime-readiness policy from #42: #362 and #359; telemetry display correction is not controller readiness verification.
- Reference wiring and resource budgets from #3: #356 and #359; logical composition does not demonstrate physical allocation.

## Change control

For each change request, record source, current text, rationale, alternatives, affected requirement/clauses, design, interfaces, code, configurations, tests, publications and prior verification applicability. Link to the [change-request register](../architecture/24-change-requests.md) and #367. Requirements board and domain owner decide at the affected gate or weekly review: accept, reject, defer with owner/due gate, or withdraw. Only an authorized decision with identity, date, exact revision and scope changes Proposed to Dispositioned. For normative changes regenerate controlled publications, traceability, hashes and approval metadata. Never reuse a signature for changed bytes. Preserve historical records explicitly as historical, not terminology exemptions.

## Configuration management

Use a named branch, issue, reviewed change set and exact revision. Record controlled inputs, applicable toolchain/dependency versions, configuration, generated-file digests and evidence locations. No force updates to main or historical release tags. Require the exact final candidate checks and review actual outcomes; skipped/canceled jobs are not success. Independent approval requires a qualified person other than the author, with conflict declaration. Until maintainers assign actual authorized GitHub reviewers and configure required reviews (#376), the repository does not meet the independent-review gate. Do not substitute an AI or self-review. Evidence references name run ID, job, revision, configuration, artifacts, scope and limitations; retain negative results.

## Quality assurance

Quality owner proposes an independent reviewer for each baseline and release gate, separate from authoring or implementation. Review need/requirement trace, design boundary, source and test coverage, publication and terminology consistency, approval/claim labels, failures and change/risk dispositions. Use the generated independent review inputs and record reviewer identity, organization, competence, role, conflicts, revision, scope, findings, rationale, result and authentic sign-off. No approval is implied by a generated checklist. Review every issue's exit criteria before closure; report blocked items and unresolved risks. Review metrics at each weekly meeting and gate using the [measurement plan](../verification/measurement-plan.md).

## Risk management

Review all 23 risks at each gate, weekly and on triggers. Record date, exact revision, risk owner, probability/impact, mitigation and actual evidence, residual risk, required action, due gate and owner decision. Link RISK-001/002/003/011/020 to #356/#357; 004/005/006/010/012/016/023 to #374; 007/018/022 to #319/#371; 008 to #372; 009/014 to #318/#368; 013 to #367; 015 to #362; 017 to #379; 019/021 to #381/#373. Risk owners must confirm scope and residual disposition. No risk is closed by time elapsed, merge or unrelated test.
