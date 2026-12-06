# Local diagnostic session candidate (VDC / IDC-12)

Status: implemented candidate; tests NOT RUN at staging. No protocol conformance,
physical validation, independent acceptance, or production authentication claim.

The optional local service wraps the validated four-role Renode capture reader.
It does not create an alternate simulation engine or issue vehicle commands.
The caller supplies externally authenticated principal identity and trusted
per-role authorization, approved capture digests, topology and coverage.
The API is single-threaded; external callers must serialize access.

| Operation | Meaning |
| --- | --- |
| open / close | Allocate or release an opaque role-scoped session |
| catalog | Versioned local read operations, unsupported bindings, limits |
| inventory | Scope and capture/configuration identity |
| observations | Validated historical native observations with units and provenance |
| events | Historical gateway rejection marker, no fabricated DTC or freeze frame |
| availability | Unknown current health and unavailable live/persistent state |
| export | Scoped canonical digest-bound report and bounded successful-operation audit |

Admission limits are explicit caller parameters; idle and absolute expiration
use a local monotonic clock separate from captured ECU uptime. Sessions expire
at the boundary. Unsupported requests do not refresh idle time. Cross-principal
requests are refused; tokens are omitted from evidence. A maximum of 64
successful operations per session includes export; reserve an operation for
export before hitting the cap. Refusal audit and persistent retention are not
implemented. Local test grants are not production authentication.

Run from repository root with:

    PYTHONPATH=src python -m unittest tests.simulation.test_diagnostic_session -v

These tests use generated capture text; run with actual pinned native captures
and a separately implemented client before claiming native integration.

## Requirement mapping and remaining work

- ZARC-SVC-016: candidate local authorization, preconditions, timeout, refusal
  and concurrent-session limits. External client and production authority pending.
- ZARC-SVC-008: partial recorded source, capture-scoped epoch, local device
  monotonic time, quality, schema, correlation and configuration identity;
  build identity, synchronized clock and marker timestamp unavailable.
- ZARC-ADOPT-017: candidate local catalog; no UDS or ODX conformance.
- ZARC-SVC-015/025/026: observed marker and explicit unavailable/unknown state
  only; actual mapped DTC event qualification, debounce, occurrence, aging,
  freeze frame, storage policy, reset retention and inhibition remain open.
- ZARC-CON-019/020, ZARC-ADOPT-018, ZARC-STD-023: ISO-TP, DoIP, SOVD and
  independent version-pinned peers not implemented. OBD, ODX/OTX, calibration,
  live transport, Engineering Studio GUI and full evidence integration pending.

No frozen requirements or acceptance statuses changed. No live target,
network connection, physical ECU, or actuator operations are provided.
