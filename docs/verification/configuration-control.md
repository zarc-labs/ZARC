# Configuration and evidence control

NewtonRedRing is the sole maintainer and repository approver. Code review by the maintainer is a repository decision. A separate qualified reviewer or recipient must provide any independent evidence or acceptance required by the controlled scope.

## Protected main

The [default-branch ruleset](https://github.com/zarc-labs/ZARC/rules/28479599) requires a pull request, resolved review threads, `verify`, `verify-architecture`, `terminology`, and the CodeQL policy. The three required checks run for every pull request against `main`. GitHub checks that the proposed branch is current. Branch deletion and non-fast-forward updates are blocked. The independent approval count remains zero while the maintainer is the only eligible approver. Track that gap in [#376](https://github.com/zarc-labs/ZARC/issues/376).

Native and simulation workflows use path-based pull-request triggers. GitHub treats a workflow omitted by a path filter as a missing required check, so these checks are reviewed when applicable and included in the post-merge exact-main matrix. Before merging a change to a native or simulation workflow, inspect its applicable results, including the configuration-specific jobs. A failed or incomplete exact-main aggregate requires investigation before relying on the affected development evidence. Use the [problem-resolution process](problem-resolution.md) to record the disposition.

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
