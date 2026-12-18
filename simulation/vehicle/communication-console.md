# VDC communication console — local fixture

IDC-11 / WP17. Candidate contributions to ZARC-CON-010/012/014/018 and
ZARC-NET-007, not requirement closure. The console builds a fresh six-phase
logical fixture per subscriber; no real vehicle, native provider capture or
external network is used. It is read-only and bound to IPv4 loopback.

From the repository root:

```sh
PYTHONPATH=src python -m engineering.simulation.communication_console --port 8765
```

Open `http://127.0.0.1:8765/` to run the fixture, filter CAN, CAN FD, LIN or
Ethernet links, select a recorded phase, and inspect delivery, loss, recovery,
epochs, expiry and counters. `/events` is an actual finite HTTP SSE stream,
not a native telemetry stream. It terminates with a `done` event. Reconnecting
starts a new fixture; it does not resume a prior session.

Optional WebSocket peer: provision `websockets==16.0` separately under the
applicable dependency policy before use. This optional dependency is not
added to the required repository installation. The same observations are sent
as JSON text messages at `/events`; the local non-browser connection closes
normally after six messages. There is no remote access or production identity
claim.

```sh
PYTHONPATH=src python -m engineering.simulation.communication_console --websocket --port 8766
PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_communication*.py' -v
```

The tests exercise the HTTP/SSE peer with the standard library, the optional
upstream WebSocket client, and a distinct Node.js built-in WebSocket client
when available. Optional tests explicitly skip when their dependencies are
missing. The browser interface is authored; browser execution and full
repository integration require separate verification. Native CAN/LIN/Ethernet,
CAN XL/FlexRay/MOST, TSN/gPTP, J1939/ISOBUS/CANopen, SOME/IP/DDS/MQTT/Zenoh,
uProtocol, shared memory, independent automotive peers and physical evidence
remain outside this increment. Existing native and LIN evidence is not replaced.
No frozen requirements change, conformance or acceptance claim.
