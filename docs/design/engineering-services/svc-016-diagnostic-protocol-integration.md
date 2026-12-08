# ZARC-SVC-016: integrate bounded local diagnostic protocol and session contract

Selected host-only read-only JSON request/response binding over the existing diagnostic sessions. Preauthenticated connection principal is supplied by the transport owner, never the request; strict frames, response codes, expiration and concurrency exercised. Native ISO-TP, UDS, DoIP and approved independent protocol peer remain open.

Verification: `PYTHONPATH=src:. python -m unittest tests.simulation.test_diagnostic_protocol -v`.

Candidate implementation; requirement acceptance NOT RUN. No independent review or product acceptance is inferred.
