# Add bounded DoIP stream framing candidate

Requirement: ZARC-CON-020.

Candidate scope: Generic header and bounded stream codec for a selected version-2 message subset, with deadline, invalid-length and EOF handling. No actual vehicle discovery, routing activation, logical-address authority, connection admission, TLS or diagnostic service exchange; these remain open.

Public technical reference: https://eclipse-opensovd.github.io/classic-diagnostic-adapter/02_requirements/04_communication.html

Evidence classification: software candidate; acceptance NOT RUN. No independent peer, physical conformance, approved standard edition or safety claim. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -p 'test_diagnostic_doip.py'`.
