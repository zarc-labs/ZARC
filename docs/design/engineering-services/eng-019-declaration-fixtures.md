# ENG-019 / EVD-001 — Declaration structure fixture kit

Status: candidate only; acceptance NOT RUN. Allocation: CMP-027 / INT-022,
ADR-0019. This increment exercises the existing
`zarc.conformance/1.0.0` declaration schema, not an approved component
exchange profile or the complete conformance kit.

The executable runner uses Python and the public jsonschema package (the
repository verification environment pins version 4.26.0). It reads the
existing JSON Schema and the versioned nine-case fixture inventory, with
separately obtained SHA-256 pins for both exact byte streams. It refuses
duplicate JSON keys, unsupported schema identities and schema references.
No private tool, hosted account or network service is required at execution.

The fixture file includes valid C0 structure, missing scope, invalid level,
unexpected field, minimum/zero profiles and limitations, and duplicate
evidence identifiers. Expected validity is the fixture oracle. PASS means
the schema validator reproduced the expected verdict for each fixture,
not that the input package is compatible or the declaration is true.

Run from a source checkout with jsonschema installed:

```sh
python -m engineering.tooling.verification.declaration_conformance_fixtures \
  --schema interfaces/schemas/local-engineering/conformance.schema.json \
  --schema-sha256 EXPECTED_SCHEMA_SHA256 \
  --suite tests/fixtures/conformance/declaration-structure-v1.json \
  --suite-sha256 EXPECTED_SUITE_SHA256 \
  --out new-structure-report.json
python -m unittest tests.test_declaration_conformance_fixtures -v
```

Obtain the expected digests from an independently trusted exact release or
revision inventory, not from an untrusted replacement of the input files.
The report records the profile identity, fixture version, input fingerprints,
per-case expected/actual validity, failed schema keywords, verdict and
unsupported cases. Output never overwrites an existing report.

Remaining: approved third-party exchange profiles, semantic and package
compatibility oracles, full requirement-to-fixture coverage, schema and
fixture release pins, separately governed implementations, signed evidence
and independent executions. Structural PASS is neither product acceptance
nor certification.
