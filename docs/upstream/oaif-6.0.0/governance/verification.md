# Edition 5 candidate verification (historical)

These instructions describe the archived edition 5 workflow and its pinned verifier. The archived workflow supports candidate checks on the edition 5 branch only. For current checks and release decisions use the [edition 6 instructions](../edition6/README.md) and [release checklist](../RELEASE_CHECKLIST.md).

The workflow checks out the exact GitHub event SHA and the pinned external verifier separately. A disposable copy hosts validation. The verifier compares every tracked byte against the Git tree and runs the semantic cases and regression suite. A successful job uploads candidate.json containing the revision, verifier, run, attempt, file inventory and executed test count.

For publication use only a successful main push run at the proposed release commit. Compare every listed path, mode, size and digest to that tree. Pull request merge revisions are review evidence only. Independent review, rights clearance and an owner decision identifying that exact revision are still required before tagging.

Paths under `oaif/` and `tests/` in descriptive text, extension pointers and trace rows resolve relative to the pinned verifier’s `edition5/` directory. They are external references. The normative contract and schema paths resolve in OAIF.

The sole package register is work_packages in edition5-scope.json. Candidate checks enforce engineering evidence and the open state of manual, rights and approval decisions. WP10 requires the successful main push artifact at the exact revision. For publication, record the independent decisions separately and review any change to the candidate-only gate policy.

## Historical final evidence

Edition 5 final evidence records remain in the verifier history. The archived workflow supports candidate checks on the edition 5 branch only. Use the edition 6 release checklist for the current candidate.
