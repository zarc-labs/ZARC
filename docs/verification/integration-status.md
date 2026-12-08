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

One [ZARC CI/CD workflow](https://github.com/zarc-labs/ZARC/actions/workflows/zarc-ci.yml) runs per main push. Pull requests select quick development verification; manual invocations select quick, full, virtual or release scope. Former verification suites remain callable definitions; the generated entry point directly expands lightweight suites and calls the remaining reusable workflows. Run `python -m tools.render_zarc_ci --check` to verify that expanded job bodies match their source definitions. The [direct verdict tool](../../tools/master_ci_verdict.py) requires all selected dependencies to succeed and every unselected dependency to be skipped, recording the exact revision and scope in `verification-summary.json`. Quick and virtual results are SCOPED PASS, never full PASS. Failures produce FAIL; missing, canceled or skipped mandatory results produce INCOMPLETE. The historical [aggregate tool](../../tools/aggregate_verification.py) remains available for interpreting pre-migration workflow runs only.

A failed or incomplete verdict is a failed job and investigation record. The Quality owner links the result to [verification tracking](https://github.com/zarc-labs/ZARC/issues/391) or a corrective issue and records affected scope, root cause, correction or rerun and exact-revision evidence before a readiness claim. Never promote another revision's result. Development checks do not establish independent or physical acceptance.

Full and release modes retain all 27 previous mandatory suites, including the priority regression batch and selected native protocol checks. Publication runs after a successful full main push or main-only release invocation and retains the current-head guard. Publication is not independent or physical acceptance.

## Evidence boundaries

H0 evidence is synthetic. Host, native virtual and simulated results apply only to their exact declared configurations and cannot replace physical correlation, timing, safety/security qualification or independent H1 handoff. Preserve original failures, limitations, and acceptance records in their source revision, Actions artifacts and issue history. The active document deliberately does not duplicate dated development checkpoints or list old pull request merge sequences.

## Outstanding engineering limitations

The current detailed-design and assessment registers retain unreviewed and stale records, unallocated evidence, and incomplete interface contracts. Runtime capacity and authority, interchangeable simulation providers and live observation, and selected diagnostic protocol coverage remain subject to the applicable engineering exit criteria. The [implementation assessment](../design/engineering-services/implementation-assessment.md), [architecture finalization](../architecture/5.0.0/28-architecture-finalization.md) and [repository consistency tracker](https://github.com/zarc-labs/ZARC/issues/379) govern these open items. A cleanup or development merge is not a disposition of them.

No hardware procurement, physical flash authorization or qualification is implied.
