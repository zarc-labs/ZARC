# Add LIN scheduled observation freshness and sleep invalidation

Requirements: ZARC-ADOPT-012; ZARC-CON-012.

Candidate scope: LIN cluster result monitor with per-frame age, missing response invalidation and sleep/wake clearing; no native electrical/schedule measurement.

Evidence: candidate software only; acceptance NOT RUN. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -p 'test_lin_peer_quality.py'`.
