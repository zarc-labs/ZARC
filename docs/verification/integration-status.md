# Development integration and verification status

The active development tree targets the controlled [5.0.0 requirements](../requirements/5.0.0/README.md) (380 requirements and 46 independently scoped clauses) and [draft architecture](../architecture/5.0.0/README.md). Maintainer approval was recorded for the reviewed source snapshot `73ff514c03e1590d2449a8dddcc411dbf565546c` on 2026-12-08; see the [maintainer decision](../architecture/5.0.0/baseline.json). The formal requirements signature, independent review and formal freeze remain outstanding. Read the current approval record for requirements status. Source integration does not establish independent architecture approval, physical validation, product release or acceptance. Product acceptance remains NOT RUN; conformance is C0.

## Current sources of status

| Subject | Authoritative source |
| --- | --- |
| Requirements approval and scope | [Approval record](../requirements/5.0.0/approval.json), [manifest](../requirements/5.0.0/manifest.json) |
| Architecture and outstanding decisions | [Architecture package](../architecture/5.0.0/README.md), [independent review issue](https://github.com/zarc-labs/ZARC/issues/318) |
| Implementation and technical review | [Candidate implementation links](../design/engineering-services/candidate-implementation-links.json), [technical assessment register](../design/engineering-services/implementation-assessments.json) |
| Integration activity | [Coordination issue](https://github.com/zarc-labs/ZARC/issues/406), [open pull requests](https://github.com/zarc-labs/ZARC/pulls) |
| Verification execution | [GitHub Actions](https://github.com/zarc-labs/ZARC/actions), exact source revision and configuration |
| Outstanding qualification and readiness | [Consistency tracker](https://github.com/zarc-labs/ZARC/issues/379), [physical integration](https://github.com/zarc-labs/ZARC/issues/356), [independent recipient acceptance](https://github.com/zarc-labs/ZARC/issues/319), [release gate](https://github.com/zarc-labs/ZARC/issues/373) |

## Exact-revision development checks

The aggregate gate inventory is 27 named gates, each mapped to one workflow file in `src/engineering/tooling/verification/aggregate_verification.py`. In the current tree 10 of those files are absent and 17 are present, all of which trigger on a push to `main` and on a pull request; `verify-renode.yml` is also dispatchable by hand, but a dispatch is not its only trigger. The requirements revision, allocation traceability, architecture package, clause review inventory, prepared register and review inputs, engineering-services suites, local engineering workflow, signed records, Renode host and peripheral tooling, virtual Zephyr runtime and the isolated native protocol gates therefore produce exact-main results, while the 10 gates without a file still cannot, so the aggregate verdict remains `INCOMPLETE` for every commit. The withdrawn set is recorded deliberately in `DEFERRED_GATES` in `tests/test_aggregate_verification.py`, with the reason each one is still absent; restoring a workflow means removing its gate from that tuple in the same change. A manual dispatch run is evidence for the artifacts it retains at the revision it ran, not an exact-main gate result. Pull requests retain targeted checks for changed paths. The [aggregate verification tool](../../src/engineering/tooling/verification/aggregate_verification.py) records run IDs, attempts and actual conclusions for the exact commit in `verification-summary.json`. PASS requires all expected workflows to succeed; failures produce FAIL, and missing, canceled, skipped or unfinished workflows produce INCOMPLETE unless a failure is already recorded. Pages deployment and independent acceptance are separate.

A failed or incomplete aggregate is a failed job and investigation record. The Quality owner links the result to [verification tracking](https://github.com/zarc-labs/ZARC/issues/391) or a corrective issue and records affected scope, root cause, correction or rerun and exact-revision evidence before a readiness claim. Never promote another revision's result. Development checks do not establish independent or physical acceptance.

Ten gates remain without a workflow file because the check they name cannot run in this environment: repository terminology enforcement (it still reports unresolved context findings), the withdrawn `verify.yml` sequence (it drove the retired `tools/*` scripts), requirement semantic review (no successor to `tools/verify_requirement_review.py`), and the native-binding, native-core, simulator-readiness, clock-bridge, vehicle-demonstrator, FlexRay and TAPRIO gates, which need a Renode build, the Zephyr toolchain, provisioned QEMU/VSS artifacts, the runtime-lockstep provider or a protocol-capable host interface. Their protocol results remain whatever the last retained run at their own revision recorded, and enabling a trigger does not establish a successful run or full protocol conformance.

## Evidence boundaries

H0 evidence is synthetic. Host, native virtual and simulated results apply only to their exact declared configurations and cannot replace physical correlation, timing, safety/security qualification or independent H1 handoff. Preserve original failures, limitations, and acceptance records in their source revision, Actions artifacts and issue history. The active document deliberately does not duplicate dated development checkpoints or list old pull request merge sequences.

## Outstanding engineering limitations

The current detailed-design and assessment registers retain unreviewed and stale records, unallocated evidence, and incomplete interface contracts. Runtime capacity and authority, interchangeable simulation providers and live observation, and selected diagnostic protocol coverage remain subject to the applicable engineering exit criteria. The [implementation assessment](../design/engineering-services/implementation-assessment.md), [architecture finalization](../architecture/5.0.0/28-architecture-finalization.md) and [repository consistency tracker](https://github.com/zarc-labs/ZARC/issues/379) govern these open items. A cleanup or development merge is not a disposition of them.

No hardware procurement, physical flash authorization or qualification is implied.
