# Issue #841 — DEIX/DVM concept crosswalk

Selected public baseline: INCOSE 2024 paper “Enable Effective Digital Engineering Information Exchange using Digital Viewpoint Model (DVM) Framework,” DOI 10.1002/iis2.13214, https://www.incose.org/resource/enable-effective-digital-engineering-information-exchange-using-digital-viewpoint-model-dvm-framework/ ; public concept model https://www.omgwiki.org/MBSE/doku.php?id=mbse:digital_viewpoint_model_dvm . The four named concepts are stakeholder, digital view, digital artifact and process. Public summary is not a complete normative ontology or licensed machine-readable schema. No formal equivalence or INCOSE endorsement asserted.

ZARC exact basis c3327b6d43f8f98eb32521fbe08339370cb3e5f3; exchange-package schema blob 276a4961591da123608ae447278a9d6438f510c4; requirements.csv blob ca1cb795f040ca570d81c2a241ca0770ec75cb7a. Use one synthetic H0 local evidence package with separate future H1 recipient. Candidate mappings:

| DVM concept / concern | ZARC schema anchor | Status / missing semantics | Requirement |
|---|---|---|---|
| Digital artifact identity | artifacts[].artifact_id/path/role/media_type/sha256/bytes, package_id | Partial: digest and package-local ID; no global identity authority or full artifact ontology | ENG-001, VER-003 |
| Authoritative origin | source_manifest_sha256, generator, scope.source_authority | Partial: declared metadata; no authenticated owner/competence proof | ENG-001, ENG-006 |
| Digital view | artifacts[].role=view, scope.profile/workspace_id/disclosure | Partial: selected artifact role and scope, not full viewpoint model or automated disclosure enforcement | SUP-011, ENG-006 |
| Stakeholder | decisions[].authority/scope, scope.source_authority | Partial: roles declared; stakeholder identity, concerns and authorization not independently established | ENG-006, ENG-009 |
| Process | decisions[], evidence[], open_items[], exit | Partial: records/outcomes, not full lifecycle process model | ENG-009, EVD-002 |
| Trace / relationship | artifact_id on each evidence entry, conformance.declaration_artifact, requirement_set | Partial: explicit local references, no blanket bidirectional lifecycle graph from this schema alone | VER-001, VER-008 |
| Reuse and disclosure | scope.disclosure, evidence[].result_state, decisions[].state, limitations | Partial: separate declared result/decision; validity/invalidation and authorized access require existing separate verification and recipient contract | EVD-002, SUP-011, ENG-009 |

All requirement IDs above refer to ZARC- prefixed controlled draft entries. No mapping is a pass verdict. Unmapped: DEIX-specific vocabulary/relationship cardinality, formal ontology serialization, lifecycle review viewpoint completeness, identity resolution across organizations and authoritative policy enforcement. Preserve original source verdict and record recipient decision separately. A schema shape does not establish authenticity or competence. Review the bounded example with independent #822/#828 reviewer before claiming alignment; broader mapping and rights review remain OPEN. No controlled requirements change or outreach.
