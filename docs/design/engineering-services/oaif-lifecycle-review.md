# Governed service lifecycle compatibility review

Reference ZARC pre-main 3cad0ff986021a4b5589db3f9db37ba283847c04; service_descriptor.c blob
07321cc701d9dd379d3b38e158a90968e2ac00ee. OAIF review reference
0741c52b534628dc2db5bd291031c0db177e5a1f, governed_service.py blob
91380c05c4fdbf38c546af71269ae8070ef72b8a. Review only; no authority
transfer or deployed state change. ZARC-SVC-001, SVC-011 and SVC-028
remain candidate requirements.

| Concern | ZARC native descriptor | OAIF governed request |
| --- | --- | --- |
| Deadline exceeded | EXPIRED; STOP, HOLD or RESTART policy applied; refusal counter changes | DEADLINE; original immutable registry returned |
| Preconditions | Checked for READY only | Checked before all transitions |
| Dependencies | Recursive effective readiness; stored health can differ | Explicit transition and degradation cascade |
| Cancellation | No STARTING state in this API | STARTING to STOPPED explicitly admitted |
| Clock | uint32 elapsed subtraction | Nondecreasing completion and completion >= start |
| Refusal history | Counters may change | Registry unchanged |

These differences prohibit a blanket translation of EXPIRED to DEADLINE,
or health to OAIF lifecycle state. A future adapter must bind an explicit
operation, state-effect policy and time representation. No automatic
restart is added, no existing behavior is altered. The added native
characterization test covers the three deadline dispositions, denied
readiness, non-READY preconditions and deadline equality. Existing tests
remain. Run the existing service descriptor test target; physical timing,
cross-implementation equivalence, and requirement acceptance remain NOT RUN.
