# Alpha parallel work-package register

All exit criteria are subject to the applicable active requirement, profile and
gate. Code progress does not change independent approval or acceptance.

| WP | Work package | Dependencies / exit evidence |
| --- | --- | --- |
| 01 | Final integration | Actual final CI; preserve all frozen artifacts; record failures; merge protected revision |
| 02 | Requirement implementation assessment | 426 individual source-to-design/test/evidence reviews, exact acceptance criteria and accountable findings |
| 03 | Detailed design | 30 component and 28 ICD records; resolve concrete module, state, authority, timing and negative cases; independent review |
| 04 | Native contract | Approved schemas, bounded codec, invocation/events, admission vs feedback, independent sessions, native fixtures |
| 05 | Lifecycle and resources | Dependencies, hardware readiness, bounded transitions, release/ownership, fault isolation; native evidence |
| 06 | Engineering orchestration | H0 workspace import, controlled impact, selected builds/tests including mandatory tests and evidence validity |
| 07 | Configuration | Exact board/toolchain/provider/manifest identities, capability and budget admission, configuration matrix |
| 08 | Provider control | Versioned INT-010/016, controlled time/stimulus/faults, explicit unsupported operations, matched scenario execution |
| 09 | Evidence | Immutable typed records, artifact and configuration binding, signer trust, disclosure, independent verifier |
| 10 | Distributed simulation | Defined time owner, Renode/SIL Kit grant coordination, timestamp and replay comparisons; no silent timing equivalence |
| 11 | Communication and diagnostics | Approved native contract bindings and diagnostic authority; compatible peer and negative cases |
| 12 | Twin | Approved signal identity, unit, epoch, quality, provenance, freshness and bounded read-only visualization |
| 13 | AI | Model admission and deterministic advisory policy, no self-approval, explicit refusal/abstention, evaluation |
| 14 | Safety/security | Profile-specific mechanisms, authority and verified failure paths; accepted safety/security analysis |
| 15 | Deployment/recovery | Signed artifacts, compatibility, staged identity, confirmed health, rollback and power-loss tests |
| 16 | Measurement | Pinned workload, RAM/flash/stack/queue/timing evidence, uncertainty and physical criteria separately |
| 17 | Physical reference | DD-009 authorization, board revision, instruments, approved electrical design and tolerances |
| 18 | Independent interoperability | H1 independent organizations, permission, actual recipient verifier and decisions, cost and exit measurements |

01, 02/03, 04/05, 06/07/08/09 and preliminary 10–16 experiments may be developed
in parallel as bounded feasibility increments. Full implementation and
acceptance depend on approved design, applicable profiles, native/physical
evidence and separate recipient decisions. 17/18 cannot be completed by an AI
or simulated fixture alone. Do not mark the work packages complete based on
generated worklists or CI structure alone.

The closure state of every recorded activity is kept in the [work-package closure
register](wp-closure-register.md), which is generated from
[its register](wp-closure-register.json) and checked in CI. It records a status
per activity, the repository evidence behind it, and every external blocker with
the authority that owns it. It never marks a package `COMPLETE` while an
activity is unfinished or a blocker is open.
