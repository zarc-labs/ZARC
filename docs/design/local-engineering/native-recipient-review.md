# Vehicle software delivery review (candidate)

This adapter connects the existing verified four-ECU vehicle envelope with
recipient-specific engineering comparisons. It does not claim that the battery
declaration fixture and the vehicle-light fixture are the same component.

Use the actual successful integrated virtual vehicle workflow artifact from
the exact source commit. Obtain its expected manifest digest independently
of the artifact when required by the agreed trust policy. Then run:

```sh
PYTHONPATH=src:. python -m engineering.local_exchange.native_recipient_review \
  --bundle build/vehicle-exchange \
  --expected-digest "$MANIFEST_DIGEST" \
  --expected-source-commit "$SOURCE_COMMIT" \
  --profiles tests/fixtures/local-engineering/native-recipient-profiles.json \
  --output build/native-recipient-review.json
```

The existing envelope verifier checks complete artifact inventory, Robot
reports, firmware/model digests, raw observations and replay. The adapter
evaluates both recorded runs of both firmware variants against three synthetic
recipient contracts. All checks execute; no mandatory native test is skipped.
The body command changes from 50% to 25% in the fixture; the SUV profile
requires at least 40%, producing an expected regression, while the other
two limits include 25%. The comparison uses recorded values, not a prerecorded
PASS/FAIL table. Results remain synthetic contract assessments on a shared
SIL fixture, not acceptance by three actual manufacturers.

The report binds source revision, manifest digest, recipient profile and raw
capture digests; only separately verified native workflow evidence can
establish actual native execution. Hash equality of other images does not
authorize reuse. No physical output, synchronized time, commercial benefit or
independent authority is inferred. Acceptance NOT RUN, conformance C0.

Candidate relationship: ZARC-ENG-007, ZARC-ENG-008, ZARC-ENG-009, ZARC-VER-021,
ZARC-ADOPT-046. Review all links against the controlled acceptance criteria.
Unit tests inject presentation-shaped fixture data; the existing BundleTests
and the native campaign are separately required. No claim of requirement closure.
