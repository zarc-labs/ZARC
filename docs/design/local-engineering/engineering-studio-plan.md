# Engineering Studio delivery plan — candidate development

Basis: integration candidate b8de4250f4246b8b526ae53d1ea9c5f02766c218, owner development-integration authorization
in #406, controlled requirements 5.0.0 terminology revision pending approval.
This plan does not amend normative statements, acceptance criteria, risk-owner
decisions or the controlling baseline. Product acceptance NOT RUN, C0.

## Coordination and dependency order

Keep PR #407 on its existing verification campaign until its development
integration disposition. Stage follow-on work from its exact head without moving
that ref. One coordinator compares the final main and all agent heads, resolves
overlap and runs the next combined campaign. No independent review is inferred.

| Work item | Owner / dependency | Exit evidence |
| --- | --- | --- |
| 01 Current integration | Coordinator; PR #407 | Applicable exact-head CI and authorized merge; exact-main aggregate; record incomplete gates |
| 02 Synchronized data exchange | A with B; existing clock and CAN bridges | Real bounded native request/response linked to SIL Kit grants, ordered data and clocks, negative cases; no physical timing claim |
| 03 H0 reconciliation | C with quality; DD-006 | All 15 H0 parent rows assessed against exact criteria, including later-scope clauses as separate rows; reviewed evidence and open limitations |
| 04 Public candidate contract | C; existing one-to-many format | Versioned machine-readable scope, schema, canonical digest rules, positive/negative vectors, explicit compatibility and unsupported behavior |
| 05 Unified service | B/C; existing engines | Local read-only inspection/campaign orchestration, typed input and failure results, no new authority |
| 06 Studio | B; service and contract | Offline local report/application, independently repeatable task, no web service or privileged operation required |
| 07 Generalized supplier change | A/C; versioned dependency and reference-set definitions | Controlled value/type/unit/interface/configuration/timing/resource/dependency changes, full and selected reference evaluation, missed and unnecessary checks; native evidence separately |
| 08 Evidence validity/reuse | C and verification owner; 07 and approved policy | Unknown held, changed invalidated, same-context eligibility separate from permission; mandatory tests never waived without actual authorization |
| 09 Separate verifier | C; 04 | Standalone implementation not importing ZARC producer/engine code, matching positive/negative vectors; independent organization still required |
| 10 Benchmark | Quality/program owner; 05–09 | Matched inputs, functionality, evidence burden, per-party active/wait time, support, setup and recurring/exit costs; record uncertainty and negative results |
| 11 H1 pilot | Program owner; 03,04,08–10 | Authorized supplier and independent recipient, lawful export, selected peer, actual permission/decisions, budget and exit plan |
| 12 Executive evidence view | B; 01 and verified artifacts | Revision-bound evidence and limitations, no unexecuted or synthetic result promoted to product acceptance |

Workstreams 02, 03/04/09, 05/06/12 and 07/08/10 can be prepared in parallel
using stable interfaces. 11 requires actual external participants and approval.
Keep the existing controlled 380 requirements and 46 clauses unchanged.
All other selected profiles continue in the 18-work-package register.
This increment is a synthetic local Studio preview and contract candidate, not
a release-ready installable product, a synchronized simulator implementation,
or evidence of H1 acceptance.

## Entry and review

Use the current H0 source fixtures, read-only validation, existing one-to-many
campaign and permission processor. Do not copy a supplier internal workspace
into a public site. The preview exports only synthetic recipient review results.
A local generated HTML report is an engineering preview, not a hosted
collaboration application. The executable campaign remains the underlying engine.
The independent verifier candidate checks declared records and pin consistency;
it cannot verify actual source authenticity or hidden evidence by digest alone.
