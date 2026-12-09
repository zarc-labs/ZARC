# Candidate local engineering exchange contract, version 1

Development-only synthetic format. Not an approved H1 specification or an
amendment to the controlled SRS. The portable delivery wraps the existing
one-to-many recipient record; no producer fields or digest domains are changed.
Only local JSON files are supported. No network service, real organization
authorization, signature scheme, native measurement or mandatory test reduction
is established by this format.

## Supported subset

- Version: exactly `synthetic.one-to-many-delivery/1`.
- Required capabilities, in order: `declared-limit-check`, `sha256-pin`,
  `scoped-synthetic-observation`. No extensions, unknown fields or other
  versions are accepted. Compatibility: version 1 with version 1 only.
  No deprecation window or other version is admitted yet.
- Checks, in order: CHECK-CHARGE (A, strictly positive, maximum) and
  CHECK-EFFICIENCY (ratio, greater than zero and at most one, minimum).
  Limits come from a separately selected recipient profile, not the sender.
- PASS means the declared value satisfies the comparison, FAIL means it does
  not. UNRESOLVED means null observed value; no result is inferred.
- The active fact/revision is separately identified. Retention requires the
  original sealed passing observation to be byte-equivalent at the JSON value
  level; the authorized source-backed verifier is required to establish actual
  unchanged dependency projection. This standalone verifier does not authorize
  reuse or validate the truth of a producer's full-reference comparison.
- A digest is lowercase SHA-256 over deterministic UTF-8 JSON with keys sorted,
  compact separators, literal non-ASCII, Python 3 JSON number encoding and no
  NaN/Infinity. This is the existing ZARC candidate encoding, not an assertion
  of RFC 8785 compatibility. For this subset, use Python 3.10+ as the pinned
  encoding reference. Duplicate keys, unsupported fields and oversized inputs
  (2 MiB limit per file) are refused. General cross-language numeric
  canonicalization is still a design decision.
- Expected whole-delivery digest and source manifest digest must be supplied
  separately from a trusted process. A locally derived pin demonstrates only
  reproducibility. Neither a hash nor a consistent declared comparison proves
  source authenticity, actual measurement, independent decision or acceptance.
- Producer decision NOT_RECORDED; acceptance NOT RUN; conformance C0.
  Recipient review is a distinct output, not a rewrite of the source record.

The shape and types are in [delivery schema](../../../interfaces/schemas/engineering-exchange/delivery.json).
Semantic rules and negative vectors are executable with the standalone
`src/engineering/tooling/studio/exchange_recipient_verifier.py`. It imports no ZARC modules; Python
standard library only. The existing source-backed verifier remains necessary
for authorized source equivalence. A separate code implementation maintained
by ZARC is not an independent organization.

## Reproduce

Run the Studio preview to create a synthetic delivery, profile and local pin
file for each recipient. Copy the standalone verifier, one delivery and its
selected profile to a separate directory without the producer package. Supply
the expected pins through the agreed trusted process (the local generated pin
file is only suitable for a synthetic loopback):

```sh
python -m engineering.tooling.studio.exchange_recipient_verifier --delivery delivery.json --profile profile.json --expected-delivery-sha256 "$DELIVERY_PIN" --expected-source-sha256 "$SOURCE_PIN"
```

Exit 0 means declared-record checks passed, including a properly declared
failed engineering comparison. Exit 2 means refusal. The review-required flag
does not authorize acceptance. Actual participant authorization and independent
peer conformance remain H1 tasks (#319).
