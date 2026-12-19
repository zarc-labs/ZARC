# Machine-readable candidate definitions

- interface.schema.json: JSON Schema Draft 2020-12 structural definition of oaif/2.0.0. All structural objects are closed except namespaced extension payloads (informational or explicitly mandatory; mandatory specifications are separately pinned and require admission). No remote schema retrieval needed by the reference checker.
- profiles.json: profile-to-required-facet registry; semantic checker resolves it.
- binding.schema.json: review-only mapping record, separate from the contract. No runtime binding generation is asserted.
- composition.schema.json: review-only graph with exact identity/version/digest and component roles; not a runtime topology or deployment descriptor.
- wire-plan.schema.json: exact per-member versioned executable slice plan, cross-checked semantically against the source.
- model-plan.schema.json and native-plan.schema.json: exact per-member restricted model or native API exercise plans. These plans cannot be interpreted as runtime admission.
- binding-catalog.schema.json: global evaluation register, with planned and executable-slice states only; no qualified state asserted.
- qualification.schema.json: offline evidence-intake report with exact catalog identity, implementation/contract pins, campaign status and artifact identities; no automatic qualification.
- value.schema.json and review-payload.schema.json: portable review value and exact contract-pinned envelope structure; semantic checking against the contract is also required.
- baseline.schema.json: file inventory and digest manifest for the non-normative candidate freeze.
- Semantic rules in specification/core.md and profiles.md are additional to these schemas. A schema pass is not semantic or runtime conformance.

The specifications and schemas are versioned together. Reconcile contradictions before admission.
