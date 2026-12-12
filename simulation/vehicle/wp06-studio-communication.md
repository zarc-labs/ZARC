# WP06 Studio communication integration

The read-only reference Studio projects verified local datagram transcripts or
logical frame inputs from current and caller-pinned recorded host sessions.
No host datagram or logical input constitutes automotive wire traffic.

Select a separate provider fixture with `--communication-profile`:
host-only (default), functional-reference, can, canfd, canxl, lin, flexray,
ethernet, tsn, isotp, j1939, canopen, isobus, virtual-kernel, regression.
Native profiles reuse existing fixed benign isolated virtual-kernel fixtures;
they never provision interfaces or attach to a physical vehicle. The model
profiles reuse existing LIN cluster, FlexRay static-slot, Ethernet logical
session and TSN gate implementations. Missing or failed providers remain
FAILED_OR_UNAVAILABLE; separate fixture results are not whole-vehicle graph
traffic or physical conformance. Provider clocks are not correlated.

Optional `--signal-database` accepts a bounded JSON display mapping:
`{"schema":"zarc.studio-signal-database/1","signals":[{"source":"sensor","signal":"speed","label":"Vehicle speed"}]}`.
Only allocated graph outputs can be labeled; this is not a DBC/LDF parser.
The completed /communication resource exports observations, provider-scoped
records and digests, database identity, route allocation and clock boundaries.
Recorded sessions do not invent datagram evidence or execute a new provider.
Each captured communication projection binds the matched host record digest.
Separate fixture execution starts only after admission of the evidence and
leaves the read-only Studio available for snapshots. Current and recorded
sessions share the optional display mapping, not observations. The export is
unavailable until the selected source has a completed communication report.
The monitor filters by protocol and selected frame, with provider timing/error
details separately.

| ST | Implemented scope / remaining limitation |
| --- | --- |
| 055 | Studio selection invokes existing isolated CAN/CAN FD fixture; graph traffic remains local. |
| 056 | CAN XL selection invokes existing dedicated XL virtual fixture. |
| 057 | LIN scheduled functional cluster observation, including missing response; PTY not selected here. |
| 058 | FlexRay static-slot model; native SIL Kit workflow is separate. |
| 059 | Ethernet functional session and TSN gate model; TAPRIO native workflow separate. |
| 060 | Existing isolated read-only diagnostic ISO-TP fixture. |
| 061 | Existing isolated J1939, CANopen and ISOBUS fixtures. |
| 062 | Bounded configurable graph signal labels; standard database formats remain open. |
| 063 | Current transcript and recorded logical input inspection; raw external bus capture remains open. |
| 064 | Separate logical timing observations, no cross-clock correlation. |
| 065 | Existing functional loss/expiry and provider failures; not physical error measurement. |
| 066 | Route chain and hop identifiers, declared gateway allocation only. |
| 067 | Digest-bound provider records and completed JSON export. |
| 068 | Selectable regression profile and authored unit/integration tests; execution not verified in authoring session. |

Run `PYTHONPATH=src:. python -m engineering.simulation.reference_studio --communication-profile regression`
only in a dedicated isolated fixture environment. No physical or product
acceptance, reverse authority or frozen requirements changes.

## Follow-up implementation

`graph-virtual` routes fixed synthetic graph hops through the existing
SocketCAN FD codec on the dedicated pre-provisioned vcan-zarc and private
IPv4 loopback UDP sockets for declared Ethernet hops. The graph consumes the
received value; completed transcripts are independently compared with logical
inputs. Host elapsed nanoseconds include software overhead and are not bus
timing. No physical interface is configured or used. The four logical CAN FD
domains share the dedicated test interface; no bus isolation claim.

`lin-pty` and `tsn-taprio` select the existing serial observation and
read-only TAPRIO paths. An owner may supply the locally built, hash-pinned
FlexRay probe and isolated registry via --flexray-probe and --flexray-probe-sha256.
--lin-ldf / --lin-ldf-sha256 reuse the existing selected LDF parser and run
the admitted schedule. --can-dbc / --can-dbc-sha256 admit a strict little-endian
integer DBC subset; no multiplexing, extended IDs, arbitrary scaling or
unsupported grammar is silently accepted. The DBC inventory is displayed;
automatic mapping of DBC messages to arbitrary graph ports remains outside
this selected fixture.

Existing native workflows remain separate prerequisite environments. No
physical conformance, cross-clock synchronization, production acceptance or
target firmware execution is inferred. Tests are authored, not run by the
authoring session.

## Recorded CAN, synchronized campaign and headless execution

A selected hash-pinned DBC now admits Intel and Motorola integer signals
(identity scaling). With graph-virtual, an optional selected DBC must
decode the actual fixed CAN FD fixture payload exactly into sequence,
connection_id and value. The fixture DBC is at simulation/vehicle/wp06-graph.dbc.

--can-capture and --can-capture-sha256 accept a bounded caller-pinned JSON
record with schema zarc.recorded-can/1, database_sha256, clock, and records
containing timestamp_ns, protocol (can/canfd), identifier and payload_hex.
The selected DBC must match the capture pin; timestamps must be nondecreasing.
Inspection is read-only and does not authenticate a capture producer.

--synchronized-capture, --synchronized-capture-commit and
--synchronized-capture-sha256 reuse the existing synchronized replay verifier
on a retained campaign. Its grant timeline is kept distinct from host elapsed
durations and physical timing. Per-route summaries include min, max and p95
host elapsed durations only when measured.

--communication-report PATH runs a new selected Studio campaign once without
serving HTTP. It rejects interactive replay-source options before any
provider fixture executes; pinned supplemental observations remain supported.
All companion arguments and output-directory admission are checked up front.
A complete digest-matched JSON report is published atomically as a new file
on a filesystem supporting same-directory hard links. Existing destinations
are never replaced; interrupted serialization or failed publication does not
leave a partial destination report. The command returns nonzero for incomplete
provider campaigns, retaining the completed report with its explicit verdict.
Tests are authored; execution and physical qualification are not asserted.

## Integrated graph regression and path inspector

The additional graph-regression profile executes the existing virtual graph
campaign and all selected existing native and model providers. It includes
the separate functional loss, expiry and recovery checks. A full selected
campaign also requires the pinned LDF, graph DBC, FlexRay fixture, recorded
CAN capture and synchronized campaign inputs. The report lists each check
individually and marks missing, failed or unavailable checks INCOMPLETE;
headless execution returns nonzero. No fallback is substituted for an
unavailable graph transport. A host graph completion is not an integrated
campaign pass. These are development checks, not product acceptance.

The Studio communication table now shows the network, hop and actual
transport separately from the declared protocol. The route inspector displays
ordered observed hops for the selected frame and route, with the declared
gateways and scope. No gateway firmware execution or cross-clock correlation
is inferred from that projection.

The implementation and tests are committed; the authoring session did not
execute the native provider prerequisites or establish physical conformance.

## Retained transport replay and regression gate

A completed current local datagram or selected virtual graph run retains its
original digest-bound transport envelope. The read-only Studio exposes
/transport-record (and /recorded/transport-record for a retained session);
the link is unavailable before completed admission or for sources without
a transport envelope. Save the JSON and independently retain the expected
record_sha256. The existing --recording / --recording-sha256 pair now accepts
the original host, local datagram, or virtual graph envelope. Replay
independently checks the nested host record and every allocated hop, uses
historical observation labels, and does not execute providers or replay
messages onto an interface. The digest is content integrity, not proof of
producer identity or physical execution.

The existing smoke gate includes the WP06 communication, provider inputs,
recorded CAN, integrated campaign, headless and integrated Studio regression
suites. Native fixture dependencies and physical qualification remain
separate. No test result is asserted by adding the gate.
