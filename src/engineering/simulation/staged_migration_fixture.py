# SPDX-License-Identifier: MIT
"""Original synthetic descriptions and unchanged benign peer/legacy receiver."""
from struct import Struct

DBC = b'''VERSION "bench-1"
BO_ 42 Bench: 2 Peer
 SG_ Reading : 0|8@1+ (0.5,-1) [-1|126.5] "count" Sink
'''
LDF = b'''LIN_description_file;
LIN_protocol_version = "2.2";
LIN_language_version = "2.2";
LIN_speed = 19.2 kbps;
Nodes { Master: Sink, 5 ms, 0.1 ms; Slaves: Peer; }
Signals { Reading: 4, 3, Peer, Sink; }
Frames { Status: 0x10, Peer, 1 { Reading, 0; } }
Schedule_tables { Main { Status delay 5 ms; } }
'''
RIGHTS = b"Original synthetic fixture for ZARC; MIT; no third-party description."
CONFIG = {"clock": "bench-logical", "period_ns": 5_000_000, "cycles": 3,
          "peer": "Peer", "receiver": "Sink", "lin_unit": "count"}
ABI = Struct("=IB3x8s")


def peer_cycle(index):
    """Independent fixed byte producer; no knowledge of migrated metadata."""
    if index not in range(CONFIG["cycles"]):
        raise ValueError("cycle outside fixed fixture")
    if index == 2:
        return None, None
    can_raw, lin_raw = ((6, 3), (10, 7))[index]
    return ABI.pack(42, 2, bytes((can_raw, 0))), bytes((lin_raw,))


def legacy_read(can_frame, lin_payload):
    """Existing-style fixed benign receiver, independent of both importers."""
    can_value = None
    if can_frame is not None:
        identifier, length, payload = ABI.unpack(can_frame)
        if identifier == 42 and length == 2 and payload[0] != 255:
            # The fixed fixture has half-count resolution and offset -1.
            half_counts = payload[0] - 2
            magnitude = abs(half_counts)
            can_value = f"{'-' if half_counts < 0 else ''}{magnitude // 2}.{5 if magnitude % 2 else 0}"
    lin_value = None if lin_payload is None else str(lin_payload[0] & 15)
    return can_value, lin_value
