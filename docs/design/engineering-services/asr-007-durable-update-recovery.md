# ZARC-ASR-007: persist deployment boundaries and reconcile restart identity

Single-unit local transactional journal for the admitted synthetic deployment state machine, atomic transitions, interruption recovery and actual observed identity reconciliation. Physical power-loss/flash/boot evidence, storage admission and trusted hardware observations remain open.

Verification: `PYTHONPATH=src:. python -m unittest tests.engineering_services.test_deployment_journal -v`.

Candidate implementation; requirement acceptance NOT RUN. No independent review or product acceptance is inferred.

A bounded virtual artifact provider now stores the actual original and candidate
bytes with the deployment checkpoint in one SQLite transaction. Signed update
admission precedes staging; trial selection and acceptance or restoration of
the original bytes are explicit. A failed trial stays RECOVERY_BLOCKED across
reopen until a separately authorized healthy observation of the previous image
is supplied; merely reading the retained image does not restore READY.
Reopen validates the complete two-image
inventory and hashes. The provider returns selected bytes to an external
virtual loader; it does not execute them or infer guest health. Durability
assumes a trusted local SQLite filesystem and does not provide authenticated
anti-rollback storage, target bootloader integration or physical power-loss
qualification.

Additional regression: `PYTHONPATH=src:. python -m unittest tests.engineering_services.test_virtual_artifact_deployment -v`.
