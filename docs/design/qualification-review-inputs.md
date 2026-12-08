# Qualification review input validation

The qualification plan generator retains each requirement and scoped clause.
The qualification review API consumes its complete 426-row worklist with an
external fingerprint and an externally pinned case allocation campaign. Each
selected case binds the exact worklist row, source revision, configuration,
environment, expected-result bytes and declared scope review reference.
Producer observations and reviewer dispositions require separate detached
Ed25519 signatures against externally supplied key pins. Raw observation bytes
are checked before use. Source failures, deviations, disagreement, missing
cases and unselected scope remain visible; a parent result never covers a
clause. No review input is automatically a product acceptance.

The independent reviewer and producer allocations must name different
identities, organizations and keys. These are externally declared identities;
real independence, competence, lawful authority, approved allocation,
measurement authenticity and product safety/cybersecurity acceptance remain
accountable external decisions. The included tests generate temporary
development keys and synthetic observations only. They are not independent
qualification evidence. Product acceptance remains NOT RUN.
