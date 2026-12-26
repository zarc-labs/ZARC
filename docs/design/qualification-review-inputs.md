# Qualification review input validation

The qualification plan generator retains each requirement and scoped clause.
The qualification review API consumes its complete worklist (currently 382 requirements and
46 scoped clauses; 428 rows) with an external fingerprint and an externally pinned case allocation campaign. Each selected case binds the exact worklist row, source revision, configuration,
environment, expected-result bytes and declared scope review reference.
Producer observations and reviewer dispositions require separate detached
Ed25519 signatures against externally supplied key pins. Raw observation bytes
are checked before use. Source failures, deviations, disagreement, missing
cases and unselected scope remain visible; a parent result never covers a
clause. No review input is automatically a product acceptance.

For an opt-in case allocated with `test_id: profile-observation-v1`, a signed
producer PASS additionally checks the canonical expected-result JSON object and
first signed raw-observation JSON attachment. The four selected requirement IDs
have distinct checks:

- `ZARC-INT-002`: exactly the OAIF, ZARC and ZARC-Studio records share the
  campaign-pinned OAIF and Studio revisions, round-trip digest and refusal cases.
  These declared peer results are not independently replayed by this checker.
- `ZARC-SAF-002`: each allocated function has an applicable HIL/physical scenario
  digest or a reasoned not-applicable disposition; unresolved scope is refused.
- `ZARC-SEC-002`: normal, overload, unavailable and refused monitoring observations
  meet the allocated accounting, retention and event-size rules.
- `ZARC-ADOPT-053`: physical timing edges match allocated target, workload, sample
  count and period, deadline and jitter budgets after adding measurement uncertainty.

`review_baseline_scope` reports the pinned baseline status and every H0 worklist
item lacking consistent selected review input. It never uses that status to
award acceptance. The caller must supply the actual manifest bytes and trusted
baseline status from the same checkout.

Digest fields in records bind identities; the validity, provenance and authorized
meaning of referenced scope and measurement material still require accountable
external review. A consistent selected input is not a qualification verdict.

The independent reviewer and producer allocations must name different
identities, organizations and keys. These are externally declared identities;
real independence, competence, lawful authority, approved allocation,
measurement authenticity and product safety/cybersecurity acceptance remain
accountable external decisions. The included tests generate temporary
development keys and synthetic observations only. They are not independent
qualification evidence. Product acceptance remains NOT RUN.
