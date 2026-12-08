# ZARC-ASR-007: persist deployment boundaries and reconcile restart identity

Single-unit local transactional journal for the admitted synthetic deployment state machine, atomic transitions, interruption recovery and actual observed identity reconciliation. Physical power-loss/flash/boot evidence, storage admission and trusted hardware observations remain open.

Verification: `PYTHONPATH=src:. python -m unittest tests.engineering_services.test_deployment_journal -v`.

Candidate implementation; requirement acceptance NOT RUN. No independent review or product acceptance is inferred.
