# ZARC-SVC-008: validate diagnostic identity and multi-service correlation

Strict normalized diagnostic record schema and independently pinned correlation allocation. Explicit missing synchronization and same-source epoch/time checks; no protected payload export. Actual native record collection and distributed clock correlation remain open.

Verification: `PYTHONPATH=src:. python -m unittest tests.simulation.test_diagnostic_identity -v`.

Candidate implementation; requirement acceptance NOT RUN. No independent review or product acceptance is inferred.
