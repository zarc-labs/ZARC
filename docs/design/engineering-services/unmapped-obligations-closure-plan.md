# Unmapped Obligations Closure Plan

Planning snapshot based on main 00476201981d095080c562a1be27e8d463a020fe and candidate register 6c0c2c8a835dddcdd8629329b418b0b2b816c58a.

- Controlled inventory: 426 obligations (380 requirements and 46 clauses).
- Explicit candidate mappings: 347; 79 remain unmapped.
- Product acceptance: NOT RUN. Candidate mappings are not completed verification.

The companion gap analysis identifies the currently unmapped obligations, including clauses. For each, inspect the complete controlled requirement and acceptance criteria, identify feasible software and documentation work, and distinguish actual hardware, supplier, review, or external approval dependencies. Do not treat this plan as a source implementation or executable test.

| Scope | Unmapped |
| --- | ---: |
| D | 12 |
| H1 | 1 |
| LAB | 4 |
| P | 43 |
| PORT | 13 |
| R | 6 |

### Interpret applicability without assuming a closure mechanism

The table above counts exactly 79 obligations at the pinned planning revision. The applicability scope describes the relevant configuration or decision context, not a determination that software work is impossible. In particular P does not establish a hardware-only obligation, PORT does not establish an exclusively supplier-owned obligation, and H1 is an independent supplier handoff rather than a blanket physical-hardware gate.

For each of the 79 rows, evaluate the exact acceptance criteria and record the applicable software, design, test, documentation, physical, independent-review and external contributions separately. A gap may require several contributions. Candidate implementation links must identify actual source and test behavior; they cannot be created solely to increase a coverage metric. Retain the evidence boundary and do not close a physical or external criterion with a synthetic fixture.


## Next steps

1. Review each gap against its exact acceptance criteria and applicable design allocation.
2. Implement and test feasible candidate behavior; link only genuine sources and tests.
3. Record external evidence obligations and owners separately.
4. Reconcile stale assessments against exact file blobs and allocation; do not clear stale flags without review.
5. Run exact-revision CI and retain independent review and physical qualification gates.
