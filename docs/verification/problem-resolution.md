# Problem resolution

Use the [repository issue template](../../.github/ISSUE_TEMPLATE.md) to record the affected commit, configuration, expected result, observed result and evidence. Follow the [security reporting policy](../../SECURITY.md) for suspected vulnerabilities. Capture incomplete or failed runs as such and retain diagnostic artifacts when available.

| Severity | Triage criterion |
| --- | --- |
| P0 | A failure invalidates a protected baseline or readiness claim, creates a material control risk, or blocks an applicable release gate. Contain the affected scope and pause the claim. |
| P1 | A reproducible functional, verification or traceability defect materially affects a declared engineering workflow. Assign an owner and corrective work before relying on the affected evidence. |
| P2 | A reproducibility, usability or documentation defect has a bounded impact or a documented workaround. Track the correction and verify its scope. |
| P3 | A clarification or minor improvement with no observed change to a declared result. Review and prioritize with the relevant owner. |

1. **Report and triage.** The maintainer confirms scope and severity, identifies which revisions and configurations are affected, and assigns the responsible role or person. A duplicate references the primary record and preserves any additional evidence.
2. **Investigate and contain.** The owner records the root cause or the evidence still needed to establish it. Record any temporary containment, which claims or downstream decisions are affected, and what would lift the containment.
3. **Correct and verify.** Link the corrective PR and a regression check when the defect is reproducible. Record the exact revision tested, configuration, run or artifact, and outcome. For merged corrections, use evidence from the exact merge revision. Record any remaining scope and required independent review.
4. **Disposition.** The maintainer records completion, deferral with rationale and owner, or supersession by a linked record. Reopen when the same cause is observed on a later revision or when the cited evidence no longer applies. Keep development verification and product acceptance separately recorded.

## Worked corrective record

[#389](https://github.com/zarc-labs/ZARC/issues/389) recorded intermittent failure of the four-ECU live capture on the baseline scenario in [run 47527439172](https://github.com/zarc-labs/ZARC/actions/runs/47527439172). The producer treated partially written UART data as a permanent validation error and obscured the reason. [PR #396](https://github.com/zarc-labs/ZARC/pull/396) validates stable, complete per-role snapshots and surfaces producer failures. The [exact merge revision's vehicle workflow](https://github.com/zarc-labs/ZARC/actions/runs/47576677424) passed the host, baseline, revised and exchange jobs. The result applies to the virtual fixture.

## Open follow-ups from the terminology review

The [historical reassessment in #345](https://github.com/zarc-labs/ZARC/issues/345) records these remaining obligations. Use the linked issues for the active dispositions.

| Follow-up | Current evidence and tracking |
| --- | --- |
| Matched repeat-effort benchmark for ZARC-VER-017 | Historical #186 records do not cover the current scope. Record the lawful matched evidence in [#319](https://github.com/zarc-labs/ZARC/issues/319) and the measurement disposition in [#370](https://github.com/zarc-labs/ZARC/issues/370). |
| Observation loss and runtime readiness | Historical #42 has been superseded. Current observation validation and stale-display containment cover specific failure modes. Integrated runtime policy remains for [#362](https://github.com/zarc-labs/ZARC/issues/362) and assurance review for [#374](https://github.com/zarc-labs/ZARC/issues/374). |
| Native wiring and allocated resource budgets | Historical #3 has been superseded in scope. Use [#356](https://github.com/zarc-labs/ZARC/issues/356) for current integration evidence and [#370](https://github.com/zarc-labs/ZARC/issues/370) for measured resource evidence. |
