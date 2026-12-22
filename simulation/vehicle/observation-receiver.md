# WP33 candidate: bounded observation receiver and stream binding

Frozen ZARC 3.0.0 partial context CON-009/012/014/015/016/018/023;
CMP-002/009, INT-003/004, ADR-0003/0007. Uses the earlier candidate
`typed_observation` schema and encoders. Read-only synthetic observations,
not an approved signal/vehicle, operation authority or existing native provider.

## Candidate interface and state

A single-owner `Receiver(routes, receiver_clock="host")` preallocates at most
16 distinct link/producer routes. Each `Route` fixes link, producer, producer
clock identity, binding (JSON/CBOR/Protobuf), maximum age in fixture ticks.
Each link retains one highest-generation observation and a conflict watermark;
no unbounded event queue, retry history or automatic route admission. Configuration
and identifiers are strictly validated. A caller-owned logical receiver clock
advances monotonically by `advance(now)`; this is not physical timing evidence.

`open(link, session, epoch, clock=None)` requires strictly increasing nonzero
session, nondecreasing nonzero producer boot epoch. Session is link-local and
never substitutes for the producer epoch. A different boot epoch clears retained
generation history. An open link must be closed before reopening. `set_clock`
requires a new increasing synchronization epoch, correct identities and explicit
integer offset and uncertainty. `lose_clock` and `close` immediately hide values
and require snapshot recovery. All lifecycle inputs are trusted fixture control
inputs, not authentication or actual clock synchronization. No wraparound or
persisted restart guarantee; exhaustion requires a newly configured receiver.

`receive(link, session, kind, payload)` validates the selected binding, pinned
producer and epoch. `snapshot` establishes the current generation, including
recovery from gaps; `event` requires contiguous generation, otherwise retains
its watermark and requires a snapshot at or beyond it. Old generations/ticks
are refused. Exact duplicate events never renew freshness. Conflicting same-generation values invalidate the observation and require a strictly newer
snapshot; no automatic choice of conflicting data. Malformed input, wrong
producer or stale session does not change observation state. No event buffering;
reordered missing generations cannot restore a valid snapshot. These are local
candidate policies, not a normative production interface.

`view(link)` returns metadata (link/session, boot epoch/generation, origin,
clock IDs, sync epoch, age interval at arrival and current age interval), status and only
an available value. `origin` is the provenance token of the retained record, or
null when nothing is retained; it is reported so a consumer cannot present a
`fixture`, `simulated` or `demo` value as a live runtime capture, and it is never
inferred from status or age. For a clock mapping `receiver_tick = producer_tick + offset`
with uncertainty `u`, age interval is `[now - tick - offset - u, now - tick -
offset + u]`. Both arrival and current lower bounds must be nonnegative and
current upper bound must not exceed configured maximum age; unknown or invalid
quality, absent synchronization, gap, or link loss suppresses the value. A
future/uncertain arrival is not promoted merely by advancing time. This model
assumes equal tick units and a caller-bounded offset/uncertainty; independent
clock drift estimation and synchronization validity intervals remain open.

## Local stream contract

`frame(kind, payload)` emits one byte (1 snapshot/2 event), a two-byte unsigned
big-endian length and 1–512 payload bytes. `receive_frame(sock, receiver, link,
session, timeout=1.0)` reads one frame from an already connected local stream;
exact reads with an absolute monotonic deadline (maximum 5 seconds) bound
buffering to one frame. Invalid header, EOF, I/O failure or timeout invalidates
the link; the caller must discard that stream and reconnect. Application-level
refusal preserves framing and allows the next frame. Stream ordering is the
underlying reliable stream order; no delivery guarantee on disconnect, no send
queue or retransmit implemented. Socket ownership and single-threaded receiver
mutation remain with the caller. No external listeners or physical endpoints.

## Trace and verification

| Requirement | Executable selectors in ObservationReceiverTests | Remaining gap |
| --- | --- | --- |
| ZARC-CON-009/012 | test_epoch_session_and_link_isolation, test_stream_failure_and_recovery | actual native producer/peer and local autonomy |
| ZARC-CON-014 | test_age_uncertainty_quality_and_no_duplicate_refresh, test_invalid_input_does_not_mutate_observation | real clocks, drift/sync-loss and independent measurement |
| ZARC-CON-015 | test_gap_and_snapshot_handover | concurrent snapshot/event delivery in real providers |
| ZARC-CON-016 | test_capacity_and_configuration | production admission budgets, queue/cache eviction |
| ZARC-CON-018/023 | test_real_stream_frames_all_bindings, test_fragmented_stream_and_closed_socket, test_application_refusal_does_not_break_framing | selected production transport, backpressure/overhead and native resource measurement |

Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_observation_receiver.py' -v`.
The real local socketpair tests run all available encoders; Protobuf remains
optional and absence is separately reported by the typed-observation suite.
No external or independent acceptance, safety, physical or product claim.
