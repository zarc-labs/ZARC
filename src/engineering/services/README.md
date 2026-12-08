# Candidate alpha engineering services

WP-06/07/08/09/13/14/15 development increment. Reuses H0 canonical hashing
and the native Renode observation adapter; does not replace the existing H0
validator or exchange format. Resolves an explicit candidate service/capability
manifest, dependency graph, exclusive resources, and aggregate budget
allocations. The numeric budgets in tests/fixtures/engineering-services are artificial test values,
not measured board budgets. The change plan conservatively schedules impacted
tasks plus mandatory tests and prerequisites; no automatic evidence reuse.
Provider execute means evaluation of existing native captured artifacts in this
increment, not live simulator control or synchronized co-simulation.

Advisory AI policy admits only review candidates and never gives execution or
acceptance authority. Deployment functions model verified stage, activation
identity, health and recovery transitions only; signature_verified is a
precondition supplied by an external admitted signature provider, not a
cryptographic implementation. No actual target flashing or boot manager.
Evidence records bind exact bytes to a trusted record digest, retain source
result separately from integrity and acceptance. No authenticity or signature
claim is made. Full signing, disclosure policy, physical authority, persisted
recovery and independent decision handling remain open. No active SRS changes.

## Candidate interface naming migration

The candidate-only Python service API uses descriptive function names. The following candidate schema identities are renamed together in producers, readers and fixtures. They are not approved public schemas; this change intentionally rejects the former candidate identity rather than silently reinterpret it. Previously recorded artifacts are interpreted against the source revision that produced them; no historical bytes or signatures are rewritten. No published supported contract is claimed.

| Previous candidate identity | Current candidate identity |
| --- | --- |
| `zarc.alpha-composition/1` | `zarc.service-composition/1` |
| `zarc.alpha-resolved/1` | `zarc.resolved-service-configuration/1` |
| `zarc.alpha-plan/1` | `zarc.change-plan/1` |
| `zarc.alpha-advisory-decision/1` | `zarc.advisory-decision/1` |
| `zarc.alpha-evidence/1` | `zarc.verification-record/1` |
| `zarc.alpha-update/1` | `zarc.signed-update/1` |
| `zarc.alpha-implementation-register/1` | `zarc.implementation-register/1` |
| `zarc.alpha-binding-metrics/1` | `zarc.binding-metrics/1` |

The service configuration resolver validates exact fields and bounded nonnegative integers, sorts declared dependencies, and returns a deterministic resolved configuration. The change planner creates a reviewable change plan with mandatory tests and prerequisites. See #382 for the remaining repository-wide language-aware naming review.

## Component placement review

ZARC-ENG-032 / ZARC-PL-003: `review_component_placements` evaluates
independent proposed service placements against the same admitted candidate
manifest. A refusal carries the reason and declared constraint path (including
authority, capability, resource, budget, or dependency). A successful trial
returns a candidate resolved configuration only; it does not change the
admitted configuration or grant deployment authority. The caller-supplied
component allowlist is not an authenticated policy. Only the existing single
target service composition model is covered, not cross-controller placement,
physical resources or independently approved product constraints. Acceptance
remains NOT RUN. The `CompositionTests` suite exercises independent valid
placements, refusal paths and baseline preservation.
