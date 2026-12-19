# OAIF 2.0.0 target architecture — authority graph

Record class: `MILESTONE_A_ARCHITECTURE`. Agent-authored (`DELEGATED_AGENT_ARCHITECTURE_2026-12-19`).
Not a review, approval or qualification, and it records no reviewer because none was supplied.

Read this together with `oaif-2-0-0-migration-decision-2026-12-19.md` (what was chosen) and
`oaif-200-cutover-rollback-plan-2026-12-19.md` (what would have to change to switch over). The
diagram was the missing piece: the decision record names the authorities in prose and the pins
carry them as data, but nothing showed which edge is allowed to depend on which.

## The rule the graph must satisfy

One semantic authority per concern, one direction of dependence, no cycles. ZARC and Studio may
*consume* OAIF; neither may define a parallel canonical contract, and neither may hold a floating
branch pin to the other. Every arrow below resolves to a 40-hex revision or a vendored byte, never
to a branch name.

## Authority graph

```text
                        OAIF  (interface semantics authority)
        ┌───────────────────────────────────┬──────────────────────────────────┐
        │ released:  v1.0.0 @ 234a1cda      │ candidate: 2.0.0                 │
        │  -- the authorized era            │   @ 932cdee7d47ff94adbf844c...   │
        │                                   │   tree 69285762bd0720a38ba51d8... │
        │                                   │   NOT in any published release   │
        └────────────────┬──────────────────┴───────────────────┬──────────────┘
                         │ pinned by                            │ pinned by
                         v                                      v
   docs/oaif-review-pin.json                  docs/oaif-2.0.0-candidate-pin.json
   schema /1   status REVIEW_ONLY             schema /2   status FROZEN_REVIEW_CANDIDATE
   = ZARC's authorized interface pin          milestone A, 13/13 gates carried
   (stays in force)                          consumer_cutover NOT_AUTHORIZED
                         │                                      │
        ┌────────────────┴──────────────┐   ┌───────────────────┴─────────────────┐
        v                               v   v                                     v
 ZARC src/engineering/            ZARC src/engineering/                    ZARC docs/upstream/
  integration/oaif_consumer/       integration/oaif_candidate/              oaif-2.0.0/
  (authorized path, live)          (candidate path, additive)               (declarative subset,
                                        │                                   byte-verified)
                                        v
                              vectors/oaif200-candidate/  44 artifact files
                              + governance/release-gates.json (sha256 + blob + size)
                                        │
                                        │ verified by tests/test_oaif200_candidate_pin.py,
                                        │ tests/test_oaif_candidate_authority.py
                                        v
                       VERDICT: VENDORED_PIN_VERIFIED_NOT_AUTHORIZED
                       (0 blocking; 5 claims listed as unverified, not passed)

 Studio  core/oaif2-*.mjs, core/canonical-order.mjs   <- same clause text, independent code
        │  (canonical member order = specification/core.md:26; strict decode = core.md:24)
        ├──> desktop/main.mjs      browser-graph allowlist (serves the core)
        ├──> tools/safety-approval.mjs   canonical TEXT digest, comparator authoritative
        ├──> services/oaif-deep-consumer.mjs  strict decoder on the OAIF-facing read path
        └──> tools/oaif-200-rule.mjs independent rule implementation -> vector agreement check

 cross-repo identity, one direction only:
   .github/zarc-studio-pin.json  --[pins]-->  a green Studio revision
          │                                     (rule: ancestor + lag <= 50)
          └--[read by]--> 4 ZARC workflows; never the reverse
   ZARC  --[vendors bytes from]-->  OAIF at a 40-hex commit
   Studio--[mirrors]-->  ZARC-published contract surfaces; sdk/ is generated, never hand-edited
```

## Machine-readable edges

```json
{
  "schema": "zarc.oaif200-authority-graph/1",
  "date": "2026-12-19",
  "authorities": [
    {"id": "oaif.released", "revision": "234a1cda", "kind": "published_release", "version": "1.0.0"},
    {"id": "oaif.candidate", "revision": "932cdee7d47ff94adbf844ca27daca90bb932a30",
     "tree": "69285762bd0720a38ba51d8f2b89a501153d3cf2", "kind": "frozen_review_candidate",
     "version": "2.0.0", "published_release": false}
  ],
  "pins": [
    {"record": "docs/oaif-review-pin.json", "targets": "oaif.released", "status": "REVIEW_ONLY",
     "authorized": true},
    {"record": "docs/oaif-2.0.0-candidate-pin.json", "targets": "oaif.candidate",
     "status": "FROZEN_REVIEW_CANDIDATE", "milestone": "A", "consumer_cutover": "NOT_AUTHORIZED",
     "authorized": false}
  ],
  "edges": [
    {"from": "zarc:src/engineering/integration/oaif_consumer", "to": "oaif.released", "type": "consumes"},
    {"from": "zarc:src/engineering/integration/oaif_candidate", "to": "oaif.candidate", "type": "verifies_pin"},
    {"from": "zarc:src/engineering/integration/oaif_candidate/vectors/oaif200-candidate",
     "to": "oaif.candidate", "type": "vendored_bytes", "file_count": 44},
    {"from": "zarc:docs/upstream/oaif-2.0.0", "to": "oaif.candidate", "type": "vendored_bytes"},
    {"from": "studio:core/canonical-order.mjs", "to": "oaif.candidate", "type": "implements_clause",
     "clause": "specification/core.md:26"},
    {"from": "studio:services/oaif-deep-consumer.mjs", "to": "oaif.candidate",
     "type": "implements_clause", "clause": "specification/core.md:24"},
    {"from": ".github:zarc-studio-pin.json", "to": "zarc-studio:green_revision", "type": "pins",
     "direction": "one_way", "rule": "ancestor_and_lag_le_50"}
  ],
  "forbidden": [
    "studio_defines_canonical_schema",
    "zarc_defines_parallel_canonical_schema",
    "branch_named_dependency_edge",
    "cross_repo_import_cycle",
    "unadmitted_extension_of_oaif_semantics"
  ]
}
```

## What this graph does *not* claim

- It is not an admission. `normative_admission` is `NOT_APPROVED` and `release_authorization`
  `NOT_GRANTED` on the candidate pin, verbatim from the vendored gate snapshot.
- The Studio core is an **independent implementation of the same clause text**, cross-checked by
  the vector agreement leg. Agreement between two implementations of one text is not
  interoperability with a third party, and none of it is target qualification.
- Catalog coverage is representative, not universal.
- No edge is a mutable branch URL. The Studio/OAIF identity edges resolve to 40-hex revisions; the
  `.github` pin resolves to a green Studio revision under a lag rule, and the registry's
  `bound_revisions` are snapshots rather than live pointers.
- Deterministic, hardware and runtime conformance are **not** represented here, because no measured
  evidence for them exists in this estate.
