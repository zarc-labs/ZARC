# ZARC-NET-004: isolate zonal endpoint loss and bounded resources

Frozen requirement: ZARC-NET-004.

Each allocated endpoint has its own queue, item and payload-byte reservation, domain authority and restart epoch. Loss atomically clears only the affected endpoint; unrelated endpoints retain queue content, availability and reservations. Reconnection cannot admit old epoch work. Software-only selected endpoint policy; no native scheduler, electrical or distributed deployment claim.

Verification: tests/platform/test_zonal_endpoint.py. No physical device is required by these tests. Acceptance NOT RUN until the configured verification and review are recorded.
