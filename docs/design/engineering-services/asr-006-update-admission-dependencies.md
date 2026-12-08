# ZARC-ASR-006: verify signed update and dependent-unit compatibility

Detached signature verification, independently pinned trust/dependency policy, signing authority and revocation path, exact artifact, hardware/configuration and bidirectional compatibility windows. Actual hardware identity, key custody operations and physical activation remain open.

Verification: `PYTHONPATH=src:. python -m unittest tests.engineering_services.test_update_admission -v`.

Candidate implementation; requirement acceptance NOT RUN. No independent review or product acceptance is inferred.
