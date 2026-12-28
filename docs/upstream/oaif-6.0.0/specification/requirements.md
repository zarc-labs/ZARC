# OAIF 5.0.0 contract requirements

Every mandatory OAIF obligation has one stable identifier and a machine-readable trace in
`governance/requirements-traceability.json`. A trace records the normative clause, applicable profile,
structural schema, positive and negative portable vectors, external verifier checks and expected
result. The trace is an integrity index; passing a repository check does not qualify an external
implementation.

| ID | Normative obligation | Primary clause |
| --- | --- | --- |
| R1 | Contract structure, identity, parsing and unknown-field refusal | `specification/core.md` §1 |
| R2 | Bounded types, references, ranges and value semantics | `specification/core.md` §3 |
| R3 | Deterministic canonical representation and source limits | `specification/core.md` §2 |
| R4 | Interaction kinds, outcomes and facet obligations | `specification/core.md` §4 |
| R5 | Profile applicability and conflict refusal | `specification/profiles.md` |
| R6 | Composition dimensions, seams and scope | `specification/semantics.md` |
| R7 | Evolution, compatibility and refusal of unsafe changes | `specification/semantics.md` |
| R8 | Namespaced extension admission and non-executable semantics | `specification/extensions.md` |
| R9 | Composition and migration declarations | `specification/core.md` OAIF2-035 |
| R10 | Declarative binding mappings and explicit information limits | `specification/core.md` OAIF2-025 |
| R11 | Review-value payload identity and bounded validation | `specification/review-values.md` |
| R12 | Contract-only release gates and frozen inventory | `governance/release-gates.json` |

The machine-readable trace is authoritative for coverage. A requirement without a trace, a trace with
a missing source, test, schema or vector, or a vector whose manifest entry is absent is a release audit
failure.
