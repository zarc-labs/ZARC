# ZARC-SVC-008: validate diagnostic identity and multi-service correlation

Strict normalized diagnostic record schema and independently pinned correlation allocation. Explicit missing synchronization and same-source epoch/time checks; no protected payload export. Actual native record collection and distributed clock correlation remain open.

Each source/epoch has one build and configuration identity; conflicts or regressing local timestamps are refused. Empty input yields explicit missing-source results, and declared unsynchronized clocks are distinguished from unavailable clock evidence.

Verification: `PYTHONPATH=src:. python -m unittest tests.simulation.test_diagnostic_identity -v`.

Candidate implementation; requirement acceptance NOT RUN. No independent review or product acceptance is inferred.
