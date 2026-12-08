# Exact-main dependency evidence closure

Status: HOLD until the exact selected commit completes verification.

The `zarc-ci.yml` entry point and `tools/master_ci_verdict.py` govern current direct-job development verdicts. The former API-polling `tools/aggregate_verification.py` remains for historical workflow inventories. Do not equate a queued job, earlier green commit, PR run or scoped manual run with full successful push verification for the selected main SHA.

1. Record the selected SHA and the ZARC CI/CD push run ID and attempt from the Actions page.
2. Retrieve the exact-main-verification artifact and confirm commit, full mode, verdict PASS, and PASS for all selected workflow rows. The alternate virtual campaign is NOT SELECTED in full mode. Missing, running, cancelled and failed required results do not qualify.
3. Reconcile each dependency-sensitive run's resolved package and workspace inventories, tool versions, artifact digests, test results and exclusions with that same revision.
4. Retain the summary and artifact digests with release evidence. Re-run the process after any merge or change of selected revision.

A successful aggregate is development verification, not physical acceptance or legal dependency admission. No run result is fabricated by this record. ZARC-VER-003 / ZARC-VER-021.
