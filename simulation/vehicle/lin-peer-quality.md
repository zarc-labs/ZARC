# Add LIN scheduled observation freshness and sleep invalidation

Requirements: ZARC-ADOPT-012; ZARC-CON-012.

Candidate scope: LIN cluster result monitor with per-frame age, missing response invalidation and sleep/wake clearing; no native electrical/schedule measurement.

Evidence: candidate software only; acceptance NOT RUN. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_lin_peer_quality.py'`.

Integrates the existing LIN frame codec with a bounded raw PTY receive path and per-frame stale slot rejection, sleep/wake boundary checks, checksum refusal and timeout invalidation. The independently supplied fixed response bytes exercise actual POSIX serial I/O, not LIN break/sync waveform or a physical transceiver. Failed partial streams require owner reset.
