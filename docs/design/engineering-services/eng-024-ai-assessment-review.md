# ZARC-ENG-024 — AI assessment review boundary

The local review function consumes an independently allocated, digest-pinned
policy with source commit, requirements manifest, configuration, requirement,
gate, scope, mandatory test selectors, authors and separate reviewer identities.
It accepts a pinned AI proposal with model, input and assessment digests, and
reuses exact-revision unit execution records and the existing VER-022 verdict
metadata evaluator. The human verdict must bind the policy, proposal and
execution digests together. The execution record must carry the policy's
`configuration_sha256`; a record that omits it leaves configuration
correspondence unestablished and holds the decision OPEN, and a record that
confirms a different configuration is refused as an identity mismatch.
Missing/nonpassing tests, missing or out-of-scope review, nonpassing human
verdict, undeclared independence, conflict or stale artifact identity hold the
decision OPEN.

READY_FOR_AUTHORIZED_DECISION means the supplied records are internally
consistent, not that acceptance was granted. The caller must independently
authenticate the records, reviewer authority and competence, and the complete
applicable test allocation including non-unit evidence. The AI producer never
grants acceptance. No external service or hardware required. Acceptance NOT RUN.

Run: PYTHONPATH=src:. python -m unittest tests.test_ai_assessment_review -v
