# Add bounded DoIP stream framing candidate

Requirements: ZARC-CON-020, ZARC-ADOPT-017.

Candidate scope: Generic header and bounded stream codec for a selected version-2 message subset, with deadline, invalid-length and EOF handling. Adds single synthetic route activation, explicit caller authority, address validation, diagnostic ACK and handler response over a private socket pair. Adds actual IPv4 loopback UDP vehicle-identification and TCP diagnostic exchange with a fixed synthetic VIN and existing read-only UDS catalog, including segmented-sized data, unknown DID and unsupported write refusal. One admitted local connection; production connection pool, discovery on vehicle networks, TLS, physical or external diagnostic peer remain open.

Public technical reference: https://eclipse-opensovd.github.io/classic-diagnostic-adapter/02_requirements/04_communication.html

Evidence classification: software candidate; acceptance NOT RUN. No independent peer, physical conformance, approved standard edition or safety claim. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_diagnostic_doip.py'`.

The test uses independently authored tester framing over two real kernel socket types and a separate process. No vehicle or external listener is used; local peer authority is an explicit test allocation. No ISO 13400 conformance claim.
