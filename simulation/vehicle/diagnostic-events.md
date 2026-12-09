# VDC diagnostic event and offline console candidate

Status: 11 isolated host tests PASS on the four new source/test files. The
persistence-sync fixture added with the durability correction has NOT RUN in this
revision. Prior diagnostic-session tests, full integrated regression and native execution
NOT RUN. Acceptance NOT RUN.

This increment separates synthetic event qualification from recorded ECU
observations. The synthetic namespace uses FIXTURE_ identifiers; no real
diagnostic-code mapping, vehicle command, protocol transport, or live health
verdict is asserted.

- Configurable consecutive fail/pass qualification, bounded counters, age-out
  on qualified passing samples, event enable/storage gates and frozen measurements.
- Unknown and stale measurements never become healthy; independent fixture
  functions are unaffected. A stale gap restarts qualification.
- Snapshot retention has bounded fields, policy identity and a caller-supplied
  expected digest. Restoration requires reset and restores history, not health.
  No nonvolatile hardware, anti-rollback guarantee or authentication is claimed.
- Local console creates a new offline HTML and JSON report, with separate
  synthetic and digest-pinned recorded modes. No server, live controls,
  or browser scripts. Recorded mode trusts the local caller and externally
  supplied policy, not production authentication.

Run from repository root:

    PYTHONPATH=src python -m unittest tests.simulation.test_diagnostic_events tests.simulation.test_diagnostic_console -v
    PYTHONPATH=src python -m engineering.simulation.diagnostic_console --out build/diagnostic-console

Open the generated index.html locally. Use --help for recorded-mode arguments.
A recorded-mode run requires a trusted local policy and expected capture
digests, not values invented from the capture during verification.

Candidate scope: ZARC-SVC-015/025/026 (synthetic event semantics),
ZARC-SVC-008/016 and ZARC-ADOPT-017 (recorded local session from prior increment).
No requirement closed. UDS/ISO-TP, DoIP, OBD, SOVD, ODX/OTX, calibration,
live native integration, real nonvolatile persistence, production authentication,
full Engineering Studio integration and independent protocol peers remain open.
