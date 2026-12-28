# Machine-readable candidate definitions

- interface.schema.json: JSON Schema Draft 2020-12 structural definition of oaif/3.0.0. All structural objects are closed except namespaced extension payloads (informational or explicitly mandatory; mandatory specifications are separately pinned and require admission). No remote schema retrieval needed by the reference checker.
- profiles.json: profile-to-required-facet registry; semantic checker resolves it.
- profiles.schema.json: structural gate over profiles.json, including its registry dialect label; the cross-entry rules between profiles stay in the semantic checker.
- binding.schema.json: review-only mapping record, separate from the contract. No runtime binding generation is asserted.
- composition.schema.json: review-only graph with exact identity/version/digest and component roles; not a runtime topology or deployment descriptor.
- wire-plan.schema.json: exact per-member versioned executable slice plan, cross-checked semantically against the source.
- binding-catalog.schema.json: declarative wire mapping catalog; no qualified state asserted.
- value.schema.json and review-payload.schema.json: portable review value and exact contract-pinned envelope structure; semantic checking against the contract is also required.
- release-gates.schema.json: required candidate states and evidence policies.
- baseline.schema.json: file inventory and digest manifest for the non-normative candidate freeze.
- Semantic rules in specification/core.md and profiles.md are additional to these schemas. A schema pass is not semantic or runtime conformance.

Each file here declares its canonical identity under the one base https://zarc-labs.github.io/OAIF/schemas/4/, and a schema may reference a sibling of that set by its bare file name instead of restating it: review-payload.schema.json references value.schema.json for the review document it wraps, so the envelope cannot decide differently from the schema the checker applies to the same bytes. A schema that carries such a reference is therefore not self-contained: resolving it needs the referenced file. The external reference checker resolves it from the repository checkout without retrieving anything, refusing a missing sibling as an incomplete checkout rather than validating a document against nothing. Reference resolution carries no normative weight: it admits nothing, approves nothing and qualifies nothing.

The specifications and schemas are versioned together. Reconcile contradictions before admission.

The projections.schema.json schema governs the declarative projection register. Each target carries its own closed input schema, reviewed loss statement and references to positive and negative metadata cases.
