# Signed update qualification evidence

Candidate implementation increment for ZARC-ASR-006, ZARC-ASR-007, ZARC-ASR-017 and ZARC-ENG-033. The controlled requirements register is unchanged.

The read-only verifier in `src/engineering/services/update_qualification.py` checks signed records from separately pinned custody, storage, target, health, recovery and review keys. The external policy allocates the unit, hardware, configuration, artifact identities, trust custody, storage identity, checks, durable boundaries, allowed interruption dispositions and evidence age. Each record binds the same external challenge and policy. The review binds the other five exact record digests. Raw capture bytes are required and checked against their declared digests.

| Requirement | Candidate contribution | Remaining allocation |
| --- | --- | --- |
| ZARC-ASR-006 | Verify signed custody and target observation records, exact configuration and installed identity | Authorized production custody, revocation operation, real hardware identification and admission integration |
| ZARC-ASR-007 | Require storage qualification and a capture for each allocated durable boundary and recovery disposition | Physical interruptions, qualified media and flash/boot measurements |
| ZARC-ASR-017 | Bind recovery captures and previous identity to the selected configuration | Independent recovery authorization validation under ZARC-TEC-004, physical rollback exercise and trusted epoch observation |
| ZARC-ENG-033 | Distinguish approved, failed, unavailable and pending scoped health records | Actual target health collectors, independent reviewer appointment and qualified durable decision storage |

The verifier does not interpret opaque capture contents, establish key ownership, authorize activation or perform hardware operations. Distinct keys do not establish organizational independence. External challenge allocation, trusted time, capture provenance, approval of the policy and integration with existing admission, version policy and health-decision stores remain deployment responsibilities. The same challenge can be rechecked; this function is not a replay ledger. The existing update admission, version decision, deployment journal and health decision implementations remain unchanged.

Verification: `PYTHONPATH=src:. python -m unittest -v tests.engineering_services.test_update_qualification`. Tests use generated development keys and synthetic captures; they are not physical evidence. The engineering services workflow runs these tests in the DeploymentTests matrix entry.

Requirement acceptance NOT RUN. No product conformance or physical qualification is inferred.
