# OAIF conformance

This directory contains portable contract vectors and expected structural or
semantic results. A passing vector demonstrates the behavior of the OAIF
reference validator for that vector. It does not certify an external runtime,
protocol, SDK, device, supplier, or product.

`manifest.json` identifies the conformance corpus. Vectors are deterministic and
implementation-independent.

## Semantic cases

Each semantic-cases.json row pairs an operation and input with an exact result. Validate checks the input contract. Canonical reads the source as strict JSON. Compare, binding and value use examples/temperature.json as the reference. Compose resolves embedded_speed, ai_perception, fleet_events and external_observation from examples. Gates checks the candidate gate record. REFUSE denotes invalid input. NOT_PROVEN and UNRESOLVED preserve distinct review outcomes.

## Projection metadata

For each case in projection-cases.json, select the unique target in bindings/projections.json and validate input against its metadata_schema using JSON Schema Draft 2020-12. ACCEPT_METADATA means all declared input constraints hold. REFUSE_METADATA means validation fails. A verifier must also refuse omission of any required field from a positive input.

Semantic case identifiers are stable. Add cases to the corresponding requirement's positive_vectors or negative_vectors list. Each case belongs to exactly one list and its result must match both the declared operation and the expected outcome for that side.
