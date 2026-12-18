# Exact-main dependency evidence closure


Commit pin: 99cb41ff366c28eea904e7363a5bca462bcebe28
Status: HOLD until the exact selected commit completes verification.

`src/engineering/tooling/verification/aggregate_verification.py` is the authority for exact-main workflow verdicts. Its former workflow `aggregate-verification.yml` was withdrawn from the tree, so no tracked automation produces that verdict today; assemble it from the Actions runs and the tool, and record the commands used. Do not equate a queued job, earlier green commit, PR run or manual run with a successful push verification for the selected main SHA.

1. Record the selected SHA and run IDs from the Actions page.
2. Retrieve the exact-main-verification artifact and confirm commit, verdict PASS, terminal true, and every expected workflow row PASS. Missing, running, cancelled and failed results do not qualify.
3. Reconcile each dependency-sensitive run's resolved package and workspace inventories, tool versions, artifact digests, test results and exclusions with that same revision.
4. Retain the summary and artifact digests with release evidence. Re-run the process after any merge or change of selected revision.

A successful aggregate is development verification, not physical acceptance or legal dependency admission. No run result is fabricated by this record. ZARC-VER-003 / ZARC-VER-021.
