# Development integration status

Maintainer decision: **APPROVED** on 2026-12-08 for the reviewed source snapshot `73ff514c03e1590d2449a8dddcc411dbf565546c`. The owner approved the active requirements, architecture and design deliverables. Formal requirements signing, independent review and formal baseline freeze remain separate outstanding gates; product acceptance remains NOT RUN.

See the [controlled maintainer decision](../architecture/5.0.0/baseline.json). Historical checkpoints below retain their original revision-bound status.

The repository owner requested integration into main before further development on 2026-12-05. This combines PRs #315 (H0 detailed design), #316 (H0 host prototype) and #320 (Renode feasibility), following the merge of #317 (clause evidence-planning correction). This is source integration only, superseding the earlier draft-branch merge hold for development purposes; it is not an independent review, baseline approval, or a release authorization.

- The active SRS 5.0.0 revision is pending approval after the terminology revision (PR #347), which changed the ZARC-VER-023 wording and regenerated the Word and PDF publications. The historical signed release at tag `requirements-v5.0.0` remains unchanged.
- Architecture 5.0.0-draft.1 remains a draft. Independent review issue #318 and H1 handoff issue #319 remain open.
- H0 evidence is synthetic host only. Requirements acceptance NOT RUN; C0 remains unchanged.
- Renode head 8e49ff5: GitHub reported successful native smoke, host tooling, GPIO, PWM, ADC, ADC voltage, classic CAN, peer CAN, CAN FD, peer CAN FD, flash, I2C, PWM duty, integrated telemetry and SIL Kit jobs. SPI and watchdog failed; Ethernet was in progress at the integration check. These are development results on the named head, not evidence for the combined commit or physical hardware.
- Keep the failing scenarios visible. No hardware procurement, physical flash authorization or qualification is implied.
- The combined revision requires its own CI and remains subject to protected-main rules.

Source PRs: https://github.com/zarc-labs/ZARC/pull/315, https://github.com/zarc-labs/ZARC/pull/316, https://github.com/zarc-labs/ZARC/pull/320.

## Merged development source

PR #320 merged into main at 9e6e723 after all required status and CodeQL checks
passed. All original development branches were removed by the repository's merge
cleanup; no open PRs remained at that checkpoint. Combined run 47449360810
confirmed 13/16 peripheral cases, with SPI/watchdog failed and Ethernet pending
at this checkpoint. The failed tests are not acceptance evidence. The corrective
branch retains the exact payload and native reboot criteria.

## Virtual vehicle development integration — 2026-12-05

- PR #321 merged SPI and watchdog corrections; PR #323 merged the Ethernet oracle correction. All 16 Renode peripheral jobs passed on 8b8d5e9, run 47452609513.
- PR #324 merged reproducible preparation of 426 unsigned requirement/clause review entries and the candidate physical correlation plan. Independent architecture approval remains outstanding.
- The owner requested development integration of PRs #322 and #325. Both original native variants passed their Robot scenarios, but their artifact collection failed after execution: the aggregate report is generated at the repository root rather than in the requested results directory (runs 47453508635 and 47453519613). The collector is corrected; the complete evidence exchange is not verified until a fresh successful run. No product acceptance is inferred from this merge.
- QEMU shared logical fixture, SIL Kit coordinated time grants, VSS catalog mapping and host tests passed on cf998e5 (run 47453519572). Cross-provider Renode/SIL Kit lockstep, system-wide resource measurements, physical correlation and independent H1 acceptance remain open. Architecture is draft; C0 and NOT RUN are unchanged.

## Current integrated development checkpoint

- PR #340 reconciled the native runtime, engineering services, implementation assessment and four-ECU telemetry with the architecture. PR #341 added external SDV alignment and deployment profiles; both are merged.
- PRs #342–#344 reorganized the active repository and corrected migration regressions. PR #347 revised the active requirements and publications, including the terminology of ZARC-VER-023; the previous signed release is historical, and the active revision is pending approval. All 380 requirements and 46 clauses remain allocated. No product acceptance is inferred.
- All 36 checks on the final PR #347 head `a905d705922db98e164b89985acc764c3d49b0bd` passed, including the Renode peripheral matrix and CodeQL. Main `7a36ea1d758d4d4bc97c563199016c3dfad64fb7` passed all ten reported checks and [deployed the portal](https://github.com/zarc-labs/ZARC/actions/runs/47517556162). PR #346 then corrected the prototype plan and merged at `e324f3d6534ba5f63bdec465281462cce9a107a8` with eight passing checks on its final head. These are revision-bound development results.
- Independent architecture approval, legal and risk-owner decisions, physical correlation, competitive benchmarking and independent recipient acceptance remain outstanding. H0 synthetic development results do not satisfy H1 or product acceptance.

## Exact-revision development checks

Every merge to main triggers the development verification workflows, including requirements, architecture, full host unit tests, local exchange, native core and CAN FD, Renode smoke and peripherals, QEMU, SIL Kit, synchronized clock, virtual vehicle, signed records, and review-register preparation. Pull requests retain targeted checks for changed paths. Each push run checks out the triggering commit. The aggregate verification workflow records the 18 development workflow names, run IDs, attempts and actual conclusions for that exact commit in verification-summary.json. PASS requires every expected development workflow to succeed. FAIL identifies a failed workflow; missing, canceled, skipped or unfinished workflows are INCOMPLETE. Pages deployment and independent acceptance are separate. A failed or incomplete aggregate is a failed job and durable investigation record; the Quality owner must link it to #391 or a corrective issue, identify affected scope and record root cause, correction or rerun and exact-revision evidence before a readiness claim. Never promote another revision's result. At the initial implementation of the aggregate workflow, the first result was not yet available; see the dated checkpoint below for subsequent evidence. Heavy development jobs use revision-specific concurrency groups to avoid cross-commit cancellation. Full main verification is separate from required pre-merge checks and cannot establish independent or physical acceptance. See issue #375 and the Actions results for the exact revision.

## Exact-main checkpoint — 2026-12-06

Reviewed development revision [`3f4dcb7c7db5ac2658cd120034a0a0279b057d8b`](https://github.com/zarc-labs/ZARC/commit/3f4dcb7c7db5ac2658cd120034a0a0279b057d8b). GitHub reported all 20 push workflows completed successfully, including [aggregate exact-main verification](https://github.com/zarc-labs/ZARC/actions/runs/47658510626). The [Renode peripheral matrix](https://github.com/zarc-labs/ZARC/actions/runs/47658510760) passed all 16 jobs; the [isolated Renode/SIL Kit clock bridge](https://github.com/zarc-labs/ZARC/actions/runs/47658510625) passed its clock job; the [virtual vehicle demonstrator](https://github.com/zarc-labs/ZARC/actions/runs/47658510624) passed host, native baseline, native revised and exchange jobs. [Local engineering](https://github.com/zarc-labs/ZARC/actions/runs/47658510776) and [engineering services](https://github.com/zarc-labs/ZARC/actions/runs/47658510569) also passed. These are development results for the named revision only. They do not establish full per-interface conformance, independent interoperability, physical correlation, or acceptance. Issues [#356](https://github.com/zarc-labs/ZARC/issues/356) and [#362](https://github.com/zarc-labs/ZARC/issues/362) retain those outstanding criteria. The initial freeze inventory below is historical.

## Remediation freeze

The owner paused feature work on 2026-12-05 at development revision
[4c7e98a](https://github.com/zarc-labs/ZARC/commit/4c7e98a27eb5244634dc4a9d8881d0908549175e).
The freeze permits issue fixes and their verification. The existing requirements
tag retains its historical identity. Architecture and product states advance
when their documented evidence and authorized decisions are recorded.

The [repository consistency tracker](https://github.com/zarc-labs/ZARC/issues/379)
and the issue-specific exit criteria govern closure. The initial freeze inventory
contained 39 issues.

| Issues | Exit evidence |
| --- | --- |
| #389, #390, #391, #392 | Native baseline and revised captures, complete PDF record comparisons, an exact-revision aggregate and recorded CI tool identities. |
| #375, #376, #377, #378 | Revision-bound verification, review and check enforcement, status reconciliation and requirement-level test traceability. |
| #345, #381, #382, #383, #384, #385 | Semantic terminology review, generated portal status, API and schema review, clean development commands, publication equivalence and exact-revision coverage. |
| #318, #319 | Independent architecture review and authorized H1 handoff with participant evidence. |
| #353, #354, #355, #356, #357, #358 | Stakeholder and requirement dispositions, system design review, integration and qualification evidence. |
| #359, #360, #361, #362, #363 | Software architecture, construction, unit, integration and qualification records. |
| #364, #365, #366, #367, #368, #369, #370 | Quality, configuration, problem, change, planning, risk and measurement evidence with accountable owners. |
| #371, #372, #373, #374 | Stakeholder validation, dependency obligations, release evidence and independent safety and security review. |
| #379 | Reconcile the linked work and retain the evidence for each disposition. |
