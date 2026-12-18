# VDC communication session — functional reference

Scope: IDC-11 / WP02, WP06, WP07, WP09. Candidate contributions to
ZARC-CON-010/012/014/018 and ZARC-NET-007, not requirement closure.

The in-process `CommunicationSession` admits explicit links and endpoint
membership. Its selected abstract application payload limits are CAN 8 bytes,
CAN FD 64 bytes, LIN 8 bytes, and Ethernet 1500 bytes. They do not encode wire
frames or define a complete standard profile. Ordering is FIFO with a global
submission sequence; delivery occurs at the next explicit logical step, not at
measured bus time. A full queue rejects the new message and records a count.
Link loss clears pending messages and last observations only for that link;
recovery changes its epoch and never replays old data. Freshness uses one
logical clock and an inclusive TTL; independent-clock synchronization,
uncertainty and physical timing are not established. Stop invalidates queues
and observations. No real vehicle connections or control are used.

Run from the repository root:

```sh
PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p test_communication_session.py -v
```

Existing native Renode CAN FD, LIN cluster, and synchronized provider evidence
remain separate and are not replaced by this reference. LIN controller roles,
wire scheduling and checksums belong to the existing LIN module; CAN arbitration,
CAN FD DLC and Ethernet frame encoding are not modeled here. CAN XL, FlexRay,
MOST, J1939, SOME/IP, DDS, MQTT, Zenoh, uProtocol, TSN, gPTP and other portfolio
bindings require selected upstream implementations and independent peers.
No interoperability, native execution, physical qualification, or acceptance
is claimed. Frozen requirements remain unchanged. VDC GUI integration is open.
