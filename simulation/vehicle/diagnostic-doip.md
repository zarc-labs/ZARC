# Add bounded DoIP stream framing candidate

Requirements: ZARC-CON-020, ZARC-ADOPT-017.

Candidate scope: Generic header and bounded stream codec for a selected version-2 message subset, with deadline, invalid-length and EOF handling. Adds single synthetic route activation, explicit caller authority, address validation, diagnostic ACK and handler response over a private socket pair. Adds actual IPv4 loopback UDP vehicle-identification and TCP diagnostic exchange with a fixed synthetic VIN and existing read-only UDS catalog, including segmented-sized data, unknown DID and unsupported write refusal. One admitted local connection; production connection pool, discovery on vehicle networks, TLS, physical or external diagnostic peer remain open.

Public technical reference: https://eclipse-opensovd.github.io/classic-diagnostic-adapter/02_requirements/04_communication.html

Evidence classification: software candidate; acceptance NOT RUN. No independent peer, physical conformance, approved standard edition or safety claim. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_diagnostic_doip.py'`.

The test uses independently authored tester framing over two real kernel socket types and a separate process. No vehicle or external listener is used; local peer authority is an explicit test allocation. No ISO 13400 conformance claim.

Cross-layer representation status, measured 2026-12-19 at `f5483c2d`: the fixture and the reference runtime are not interchangeable today and no test crossed them. `diagnostic_doip.py` frames the generic header at version `0x02` while `ZARC_DOIP_VERSION` is `0x03`, and each side rejects the other's inverse-byte pair, so neither can drive the other. The fixture additionally accepts payload types `0x0000` and `0x8003`, which `enum zarc_doip_type` does not declare and `zarc_doip_frame_read` rejects, and it has no path for the declared alive-check types `0x0007`/`0x0008`. `ZARC_DOIP_ACK_TOO_LARGE` is declared but unreachable. Selecting one declared header version and one payload-type profile is an open design decision, not a mechanical repair; `tests/simulation/test_diagnostic_doip.py` pins the divergence so a later change is deliberate. This note records no conformance, approval or acceptance claim.
