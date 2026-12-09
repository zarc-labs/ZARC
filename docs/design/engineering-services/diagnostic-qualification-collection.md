# Diagnostic qualification and collection increment

Scope: ZARC-SVC-008, ZARC-SVC-015, ZARC-SVC-016, ZARC-SVC-025,
ZARC-SVC-026; related ZARC-CON-032 and ZARC-ADOPT-017.
This increment does not change the frozen requirement baseline or claim acceptance.

| Requirement | Candidate implementation | Evidence still required |
| --- | --- | --- |
| SVC-008 | Finite per-source capture collection; allocated identities; source/epoch clock calibration intervals; loss, missing spans and uncertain ordering | Actual multi-controller source capture, approved clock calibration, restart/loss measurements and allocated budgets |
| SVC-015 | Native fixed-size qualification, one count per qualified episode, saturating count, freeze frame and aging | Approved event-code and aging policies, target persistence and reset retention, native integration |
| SVC-016 | Existing isolated ISO-TP/UDS/DoIP candidates; explicit DoIP route idle, lifetime and operation budgets | Approved independent tester, native target integration, simultaneous client limits and selected catalog |
| SVC-025 | Native enable/storage sample matrix with separate raw measured quality, independent evidence sink, sticky sink failure | Product-approved transitions, target durable evidence retention and power-loss verification |
| SVC-026 | Native dispatch refuses stale, unknown, failed or evidence-unavailable dependencies; independent admitted functions unaffected | Approved function dependency policies, sole actual function path integration and physical inhibition evidence |

Candidate policy decisions: qualification uses consecutive samples; disabled or unknown
measurements reset qualification but not history; storage-disabled samples do not erase
history; count-without-storage is an explicit product option; storage may begin during
an already confirmed episode without double-counting; aging counts qualified passing
samples only while storage is enabled. These are candidate decisions requiring product
approval. Evidence sink failure is sticky until controlled reinitialization. Function
dispatch is single-owner and calls only the allocated benign callback; it is not a
physical safety mechanism. The supplied admission boolean is trusted composition input,
not proof of policy approval. No external diagnostic endpoint is added.

Tests: the native fixtures run only where they are registered. `src/runtime/core/tests/CMakeLists.txt` registers `host_core_regression` plus one `host_core_<fixture>`
result for each subordinate fixture, including `diagnostic_event`,
`diagnostic_history`, `diagnostic_history_codec`, `diagnostic_transition_matrix`,
`diagnostic_recovery` and `diagnostic_direct_transition`; the packaged build
registers `core_regression`. The smoke workflow fails when a named result is
missing. The journal, file and read-only application fixtures under
`applications/` are host-only builds that this inventory does not compile, so
their results are recorded separately and are not claimed here.
Python tests:
`PYTHONPATH=src:. python -m unittest discover -s tests/simulation -p 'test_diagnostic*.py' -v`.
Clock calibration inputs must be independently pinned; the collector does not measure
or assert actual synchronization. Capture streams are finite, not live transport.
All acceptance remains NOT RUN until the approved evidence is available.

Native history increment: policy identity is bound on first sample or restore;
substituting another code, threshold or policy is refused. Versioned historical
records contain occurrence count, saturation, incomplete-evidence marking, freeze
frame and frame epoch. The event keeps the frame epoch it accepted, so the same
frame cannot be re-saved under another capture identity; a new capture or an
aging expiry clears the association. The storage provider owns authenticated,
rollback-protected serialization; failed read/write leaves an explicit
unavailable state. Such a failure is recovered only through an explicitly
verified replacement sink, which discards the unrepairable occurrence count and
freeze frame and keeps the policy binding. Reset never restores measured health
or function authority. Tests cover 96 combinations of previous and next
enable/storage conditions, measured quality and occurrence policies, plus every
direct transition between qualified states. The in-memory test provider is not
evidence of physical persistence. Timestamps are one strictly increasing 32-bit
millisecond counter per run: a counter rollover or restart is a discontinuity
handled by saving history and restoring into a fresh zero-initialized event. The
capture owner supplies the retained frame epoch; product integration must bind
it to actual source records and to the reset identity of the clock. No product
approval or acceptance is asserted.

Native SIL collection integration: the existing vehicle evidence campaign now
projects both actual four-role UART captures into metadata-only correlation
reports using observed local ticks, scoped run epochs, selected configuration
identity, and checked ELF digests. The generated artifact is
`diagnostic-native-correlation.json`. Same-run evidence pins are not independent
attestation. The fixture sequence allocates logical correlation but does not
establish distributed clock synchronization or physical loss accounting.
Physical clocks and loss remain explicitly unavailable. Aggregate capture bytes,
allocated span count, and per-correlation source count are bounded.

Selected native execution integration: an admitted per-service gate copies up
to four event policies and is evaluated before the normal native event,
request and mediated resource execution paths. Unselected services preserve
their existing behavior. Lifecycle readiness is distinct from diagnostic
function availability; the new query returns the latter. An epoch change
invalidates all live qualification while retaining history and sticky evidence
failures. A gated function requires fresh passing samples for every dependency.
The test exercises actual callback refusal, no generation consumption on refusal,
request admission, independent service execution, stale evidence and restart.
This is a candidate benign-service path, not physical inhibition or approved
product policy. Gate storage is caller-owned; the trusted composition/runtime
owner must preserve its lifetime and serialize access. Limits and fail-closed
all-pass semantics are candidate decisions requiring product approval.

Lifecycle requalification correction: pause, resume, stop and local fault
recovery revoke selected live diagnostic qualification even within an unchanged
controller epoch. Non-ready services refuse new qualifying samples; after a
successful transition to READY, each event requires fresh evidence before
function access. Historical occurrence and freeze-frame data and sticky
evidence failure are retained. Native regression tests exercise pause/resume,
fault recovery and same-epoch refusal with historical retention. This is a
candidate conservative policy for review, not a physical acceptance claim.

Native selected history-provider integration: bind one storage provider before
first start; restore versioned per-service/event history without restoring
current quality or authority, and persist changes to count, saturation or
freeze-frame history automatically. Identical repeated samples do not write
history. Explicit empty records are distinct from unavailable storage.
Read/write failures latch evidence unavailability and deny selected function
access; raw measured evidence remains independently handled. Tests recreate
the runtime, restore history and exercise both read and write failure.
The provider contract requires authenticated rollback-protected persistence,
a trusted epoch allocation and bounded synchronous I/O. The test double is
not proof of physical retention, power-loss behavior or target write budgets.
Volatile-only gates remain candidates, not durable implementations.

Persistence integrity follow-up: a failed restore or write revokes the event's
history-write admission until a controlled runtime recreation and successful
restore. Later measurements are still offered to the independent evidence
sink, but cannot overwrite unavailable history. The native codec defines a
canonical 40-byte little-endian record with service identity, version, policy,
count, frame epoch and frame, and rejects mismatched identity, reserved fields
and invalid record sizes. It excludes live health and authority. The codec is
an optional provider building block, not authentication or physical
persistence. Tests cover golden bytes, signed frame extremes, invalid records
and refusal of subsequent writes after storage failures. Format and
write-revocation policy are candidate choices subject to product review.

Clock-reference identity correction: each pinned calibration anchor identifies
both the common reference domain and its epoch. Numerical timestamp intervals
are not comparable across distinct reference identities, including a reference
clock restart. Reports expose per-source reference identity and consistency,
and absent source intervals are explicitly unavailable. Regression tests
exercise both mismatches, missing identity and valid matching anchors.
This strengthens declared calibration handling but does not measure a clock
or establish physical synchronization. The additional mandatory anchor fields
are a candidate calibration input contract change; no frozen SRS is changed.
