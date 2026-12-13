# VDC diagnostic event and offline console candidate

Historical increment: 11 isolated host tests passed with no retained artifact of that run
recorded in-tree. They ran against the then-current four source/test files, so the count
is a narration of the authoring session rather than evidence.
Fresh regression on the persistence and session changes,
full integrated regression and native execution remain to be demonstrated.
Acceptance NOT RUN.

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
  Host file saving commits fixture time only after replacement and directory
  synchronization on POSIX. If synchronization fails after replacement, the
  file may be visible but its durability is unconfirmed; no digest is returned.
  The existing v1 history schema and its storage-based occurrence semantics
  are retained. No nonvolatile hardware, anti-rollback guarantee or authentication
  is claimed.
- Local console creates a new offline HTML and JSON report, with separate
  synthetic and digest-pinned recorded modes. No server, live controls,
  or browser scripts. Recorded mode trusts the local caller and externally
  supplied policy, not production authentication. A session constructs only
  the requested read payload; export retains the session audit before closure.
  Closing or expiring a session discards its volatile audit.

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
