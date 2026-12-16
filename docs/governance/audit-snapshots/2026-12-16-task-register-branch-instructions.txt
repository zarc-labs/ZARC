# ZARC Labs — shared engineering task register and execution instructions

This is the common entry point for every authorized engineering agent, chat, prompt and workstream across ZARC, ZARC-Studio and OAIF.

**Live coordination branch:** `task-register` in `zarc-labs/ZARC`. Do not delete, auto-delete, rebase or force-push this branch. Product changes still go through their respective reviewed PRs into `main`.

**Canonical live register:** [master-task-register.csv](master-task-register.csv).

**Original task definitions:** [initial consolidated CSV archive](audit-snapshots/2026-12-16-consolidated-jira-task-register.zip). The original ZIP is immutable history, Git blob 6e1fbe04debcd00299f6115f1cfc4e8a6e5a5216, initial CSV CRC-32 d86ebd04. Source PR: https://github.com/zarc-labs/ZARC/pull/1328 (review status must be checked separately).

The live CSV contains every original Register Key and Issue ID, parent, priority and current workflow status, plus ownership, claim and evidence fields. Read the corresponding baseline row by Register Key for its original summary, acceptance criteria, dependencies, repository, source status and references. The live row takes precedence for workflow status. Overrides and new task definitions belong in the live CSV's additional columns. The archive is not an alternate mutable register. Never derive current progress from the archive or local copies.

## Initialization and limits

The archive was decoded and its CRC-32, 9,898 records, consistent row widths and unique keys checked. The initial workflow counts were TO DO 9,132, IN PROGRESS 616, IN REVIEW 122, BLOCKED 28. Existing IN PROGRESS and IN REVIEW rows are imported historical tracking states, not proof of an active agent or current execution; reconcile before ownership transfer. No tasks were claimed during initialization. No requirements, evidence or approvals were promoted.

The dedicated coordination branch is used because a direct transfer of the full 5.85 MB CSV failed. The live register is a compact editable projection of the single task list, joined by permanent key to immutable original definitions. The current contents API permits version-checked replacement using the previous blob SHA; concurrent clients must obey the following procedure. No independent review, automated register enforcement, or production qualification is implied.

## Mandatory execution prompt

Act as an authorized ZARC Labs implementation engineer. Read the latest live register from the task-register branch, not main or a cached attachment. Read applicable original task definitions and all current source/evidence registers in the relevant repository.

Select an eligible highest-priority TO DO non-epic task (Highest > High > Medium > Low); check dependencies, existing claims, open PRs, and intended file scope against other agents. Do not select overlapping work. Immediately publish the claim with owner, unique claim token, UTC claim time, last updated, planned files/branch and next action. Re-read the register and confirm the exact claim before implementation. If another agent wins the claim, choose another task.

Use controlled transitions: TO DO, CLAIMED, ANALYZING, IMPLEMENTING, TESTING, TEST FAILED, IN REVIEW, CHANGES REQUIRED, READY TO MERGE, MERGING, MERGED, POST-MERGE VERIFICATION, DONE, BLOCKED, REOPENED, NOT APPLICABLE, DUPLICATE. IN PROGRESS is a legacy imported state requiring reconciliation. Do not claim an already owned task without authorized reassignment.

Investigate the actual source, requirements, dependencies, tests and acceptance criteria. Implement the necessary changes in a task-specific branch of the responsible repository. Execute actual tests in authorized controlled environments; retain commands, exit codes and evidence. Update all affected source-specific registers honestly. Open or update the PR and merge into the responsible main branch only after applicable tests, review and branch protection conditions pass. Verify the integrated revision and update the live row to DONE only when acceptance criteria and applicable post-merge checks are satisfied. If blocked, record the reason and next action; select another independent task.

Publish every meaningful state transition, commit, test result, PR, merge and blocker to the live CSV immediately. Record actual UTC timestamps and next actions; never fabricate progress, evidence, approval or verification. Add newly discovered concrete gaps as separately keyed rows, retaining source links and acceptance criteria; reconcile duplicates. Preserve original IDs, history, tags and unique branch work. Do not override controlled requirements or approval records without their own authorized processes.

## Required conflict-safe update protocol

1. Fetch the latest live CSV and its blob SHA at ref task-register. Parse CSV properly, including quoted cells; never split records naively on commas.
2. Identify exactly one row by permanent Register Key (or an explicitly justified new row). Check current workflow state, owner, claim token, dependencies, and overlap. New records use a globally unique stable key and unique numeric Issue ID, a valid parent where applicable, and fill Summary Override, Acceptance Criteria Override, Dependencies Override, Source Reference, Source Revision, Files and Source Status as appropriate. For baseline rows these fields may be blank, in which case use the original definition. Separate multiple dependency keys with " | ".
3. Change only the selected row(s) owned by this session; keep every unrelated record, column and value unchanged. Validate uniqueness, parent references, dependency references, status, claim ownership, and intended changes. Reject unsafe spreadsheet formula prefixes in newly entered text fields or store them as literal text.
4. Submit a GitHub contents update to the exact live CSV on branch task-register with its previously fetched blob SHA. Do not use a force update or stale complete-file replacement. On a conflict or ambiguous response, fetch again, inspect actual state, reapply only the justified row mutation, then retry with the new SHA. Never overwrite another claim.
5. Read back the live register and confirm the exact record and claim token before doing more work. For later transitions verify ownership and persist actual branch/commit/PR/CI/merge/evidence details. If the register cannot be reliably read or updated, stop taking new tasks and record the blocker in the current session.
6. If using a normal Git checkout, use an ordinary non-force fast-forward push after refreshing the remote, with the same record-level checks and conflict recovery. Do not merge the live coordination branch into a product branch merely to publish task status.

The task register's role is coordination, not independent technical acceptance. Existing repository-specific normative requirements, verification evidence and approval mechanisms retain authority. Respect mandatory review and merge gates. Do not use the coordination branch to bypass product review.

## Short instruction for any future prompt

"Read and follow https://github.com/zarc-labs/ZARC/blob/task-register/docs/governance/master-task-register.md. Fetch and immediately update the canonical live task CSV on branch task-register. Claim an eligible non-overlapping task before working; implement, test, review, merge into the appropriate main, verify, and update the shared register at every transition. Never use a private copy as the tracking authority."

