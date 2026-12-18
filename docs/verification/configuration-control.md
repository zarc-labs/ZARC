# Configuration and evidence control

NewtonRedRing is the sole maintainer and repository approver. Code review by the maintainer is a repository decision. A separate qualified reviewer or recipient must provide any independent evidence or acceptance required by the controlled scope.

## Protected main

Measured at `a2ab7f3f` on 2026-12-18, `main` is protected by **legacy branch protection only**: `deletion` and non-fast-forward updates are blocked, `required_status_checks` exists at `enforcement_level: "off"` with zero required contexts, and `required_pull_request_reviews` and `restrictions` are absent. The [default-branch ruleset](https://github.com/zarc-labs/ZARC/rules/28479599) carries a pull-request rule (zero required approvals, resolved review threads required), the CodeQL policy and three required contexts — `verify`, `verify-architecture`, `terminology` — but its enforcement is **`disabled`**, so none of it applies. Those three contexts never report either: no workflow in this repository declares a `pull_request` trigger, and none of the 88 check runs on the last green `main` commit carries them. The aggregate check that does report is `Required consolidated verification verdict`, produced by `main-verification.yml` on a push to `main`. Reconciling the platform enforcement state with this section is tracked in [#1467](https://github.com/zarc-labs/ZARC/issues/1467); until then, treat fast-forward promotion to `main` as an operator action guarded by convention, not by the platform. The independent approval count remains zero while the maintainer is the only eligible approver. Track that gap in [#376](https://github.com/zarc-labs/ZARC/issues/376).

Verification is consolidated rather than per-pull-request. Of the 57 workflows, 51 declare `workflow_call` plus `workflow_dispatch`, 6 declare `workflow_dispatch` only, and only `main-verification.yml` declares `push` (`branches: [main]`). A change is therefore evidenced by the exact-`main` aggregate run, not by checks on an open pull request, so no path-filter omission can hide a required check. Before relying on development evidence, inspect the completed run for the exact commit, including the configuration-specific jobs. A failed or incomplete exact-main aggregate requires investigation before relying on the affected development evidence. Use the [problem-resolution process](problem-resolution.md) to record the disposition.

## Identify the evidence

| Record | Identifier and control |
| --- | --- |
| Historical requirements release | The protected `requirements-v5.0.0` tag identifies the signed requirements-only release. The active revision has its own manifest and approval decision. |
| Draft architecture | Use the draft version and exact reviewed Git commit. The architecture baseline record describes its own snapshot. `main` can advance independently of that snapshot. An approved baseline identifier requires the decisions in [#318](https://github.com/zarc-labs/ZARC/issues/318). |
| Pull-request evidence | Record the PR, commit under test, workflow run and attempt, result, tool versions, configuration and limitations. |
| Merged development evidence | Use the exact main commit and the aggregate artifact. Keep run and attempt identifiers and artifact hashes with any evidence cited beyond GitHub artifact retention. |
| Independent evidence | Record the tested baseline and configuration, reviewer or recipient identity and authority, scope, decision and evidence provenance. Maintain this record separately from development reports. |

External workflow actions use full commit SHAs or image digests. The required verifier checks those references and records the software tool identities used for coverage and the publication check. When changing a pin, record its upstream release and verify the corresponding workflows before relying on their results.

## Change decisions

The maintainer records the affected baseline or exact source revision, change request and issue identifiers, affected requirements and interfaces, risk and compatibility impact, decision with rationale and date, implementation PR, and verification evidence. Requirements or architecture approval follows the applicable baseline process. A merged maintenance fix, an approved change request and an accepted product configuration have separate records.
