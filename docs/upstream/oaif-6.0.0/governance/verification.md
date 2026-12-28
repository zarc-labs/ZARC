# Candidate verification

The workflow checks out the exact GitHub event SHA and the pinned external verifier separately. A disposable copy hosts validation. The verifier compares every tracked byte against the Git tree and runs the semantic cases and regression suite. A successful job uploads candidate.json containing the revision, verifier, run, attempt, file inventory and executed test count.

For publication use only a successful main push run at the proposed release commit. Compare every listed path, mode, size and digest to that tree. Pull request merge revisions are review evidence only. Independent review, rights clearance and an owner decision identifying that exact revision are still required before tagging.

Paths under `oaif/` and `tests/` in descriptive text, extension pointers and trace rows resolve relative to the pinned verifier’s `edition5/` directory. They are external references. The normative contract and schema paths resolve in OAIF.

The sole package register is work_packages in edition5-scope.json. Candidate checks enforce engineering evidence and the open state of manual, rights and approval decisions. WP10 requires the successful main push artifact at the exact revision. For publication, record the independent decisions separately and review any change to the candidate-only gate policy.

## Final evidence check

The candidate files stay frozen. Use the final workflow mode on the exact main revision after human review. Supply an immutable commit from OAIF-verification containing release-evidence/5.0.0/<OAIF SHA>/decisions.json and a separate <key>.md evidence file for every decision. Publish only cleared, nonconfidential evidence. Final mode reads data from that commit and runs code only from the pinned verifier.

The document identifies version, revision, verifier and decisions. The decisions object must contain WP08, WP09, WP11 and the seven manual obligation IDs. Each entry must carry the same revision, APPROVED result, actor, role, rationale and lowercase sha256 of its Markdown evidence containing the full revision. Use the roles independent_specification_reviewer, rights_owner and project_owner for WP08, WP09 and WP11 respectively. For manual obligations use the disposition owner string and identify all responsible reviewers in the evidence. The independent reviewer must differ from the owner.

A successful check confirms record consistency only. Maintainers must authenticate the reviewers and their authority, verify the independent assessment and rights clearance, and compare the candidate inventory with the exact main push before publication. Keep the final evidence commit and the release bundle with the published assets. No workflow creates tags or grants release authority.
