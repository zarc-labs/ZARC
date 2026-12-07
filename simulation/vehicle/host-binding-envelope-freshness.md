# Host binding envelope budget and freshness

Trace: ZARC-CON-012, ZARC-CON-014, ZARC-CON-018, ZARC-INT-001.

The canonical request budget now includes provider-incarnation metadata, not just the application fields. Successful responses cannot regress logical tick or event sequence inside a session. An explicit reset must return epoch+1 and zero tick/sequence. A reported provider identity mismatch invalidates the current binding. Tests cover a near-limit request on an actual private Unix socket and a synthetic provider clock regression. This is a logical fixture budget, not physical wire timing or approved external ICD. Acceptance NOT RUN.
