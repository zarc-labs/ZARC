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

### Physical Hardware (P scope - 56 requirements)
- **Action needed**: Procure target hardware platforms
- **Evidence needed**: Physical test results, hardware validation reports
- **Blocked by**: Budget, hardware availability, lab setup
- **Candidate approach**: Create simulation models where possible; document hardware-specific requirements

### Supplier Integration (PORT scope - 16 requirements)
- **Action needed**: Engage supplier pilots
- **Evidence needed**: Integration test results, supplier certification
- **Blocked by**: Supplier agreements, NDA, integration environment
- **Candidate approach**: Document integration procedures; prepare supplier-facing documentation

### Documentation (D scope - 18 requirements)
- **Action needed**: Complete documentation deliverables
- **Evidence needed**: Review approvals, publication records
- **Blocked by**: Review process, approval authority
- **Candidate approach**: Draft documentation; submit for review

### Lab Setup (LAB scope - 6 requirements)
- **Action needed**: Establish physical lab
- **Evidence needed**: Calibration records, measurement reports
- **Blocked by**: Equipment procurement, lab space, instrumentation
- **Candidate approach**: Define lab procedures; prepare equipment specifications

### Standardization (R scope - 6 requirements)
- **Action needed**: Submit to standards bodies
- **Evidence needed**: Submission receipts, conformance test results
- **Blocked by**: Standards body process, fees, review cycles
- **Candidate approach**: Prepare submission packages; document conformance arguments

### Hardware Validation (H1 scope - 1 requirement)
- **Action needed**: Execute hardware validation campaign
- **Evidence needed**: Test reports, validation results
- **Blocked by**: Hardware availability, test fixture
- **Candidate approach**: Define validation procedure; prepare test cases


## Next steps

1. Review each gap against its exact acceptance criteria and applicable design allocation.
2. Implement and test feasible candidate behavior; link only genuine sources and tests.
3. Record external evidence obligations and owners separately.
4. Reconcile stale assessments against exact file blobs and allocation; do not clear stale flags without review.
5. Run exact-revision CI and retain independent review and physical qualification gates.
