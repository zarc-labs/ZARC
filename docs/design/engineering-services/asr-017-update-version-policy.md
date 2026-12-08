# ZARC-ASR-017: separate release compatibility and security epoch policy

Independent version dimensions and digest-pinned policy for selected artifact classes. Separately signed exact-scope recovery authorization with time validity and monotonic security floor; no physical rollback or production authority.

Verification: `PYTHONPATH=src:. python -m unittest tests.engineering_services.test_update_versions -v`.

Candidate implementation; requirement acceptance NOT RUN. No independent review or product acceptance is inferred.
