# SPDX-License-Identifier: Apache-2.0
"""Admission of retained host and transport evidence without executing a provider."""
from copy import deepcopy
import json
from pathlib import Path

from .reference_topology import digest, fingerprint
from .reference_twin import checked_frames
from .reference_socket_campaign import verify_delivery
from .studio_virtual_graph import verify_virtual_graph

MAX_RECORDING = 2 * 1024 * 1024


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate recording key")
        result[key] = value
    return result


def read_recording(path, expected_sha256):
    path = Path(path)
    if not path.is_file() or path.is_symlink() or path.stat().st_size > MAX_RECORDING:
        raise ValueError("recording unavailable or oversized")
    with path.open("rb") as stream:
        raw = stream.read(MAX_RECORDING + 1)
    if not raw or len(raw) > MAX_RECORDING:
        raise ValueError("recording unavailable or oversized")
    return checked_recording(json.loads(raw, object_pairs_hook=_unique), expected_sha256)


def checked_recording(envelope, expected_sha256):
    """Match the external digest, logical host reference, and all retained hops."""
    if (type(envelope) is not dict or set(envelope) != {"record", "record_sha256"}
            or type(envelope["record"]) is not dict or not digest(expected_sha256)
            or envelope["record_sha256"] != expected_sha256
            or fingerprint(envelope["record"]) != expected_sha256):
        raise ValueError("recording envelope or external pin mismatch")
    record = envelope["record"]
    schema = record.get("schema")
    if schema == "zarc.reference-host-campaign/1":
        frames, topology = checked_frames(envelope, expected_sha256)
        return frames, topology, expected_sha256, None, None, False
    virtual = schema == "zarc.virtual-graph/1"
    if not virtual and schema != "zarc.reference-socket-campaign/1":
        raise ValueError("unsupported transport recording schema")
    keys = {"schema", "host_run", "delivery", "transport", "target_execution",
            "wire_execution", "acceptance", "conformance"}
    if not virtual:
        keys.add("scope")
    transport = "DEDICATED_VCAN_FD_AND_LOOPBACK_IP" if virtual else "AF_UNIX_LOCAL_DATAGRAM_SOCKETPAIR"
    if (set(record) != keys or record["transport"] != transport
            or (not virtual and record["scope"] != "LOGICAL_ROUTE_HOP_DELIVERY")
            or record["conformance"] != "C0"
            or any(record[k] != "NOT RUN" for k in ("target_execution", "wire_execution", "acceptance"))
            or type(record["host_run"]) is not dict):
        raise ValueError("retained transport evidence scope mismatch")
    host = record["host_run"]
    host_sha = host.get("record_sha256")
    frames, topology = checked_frames(host, host_sha)
    delivery = (verify_virtual_graph if virtual else verify_delivery)(record["delivery"], frames)
    return frames, topology, host_sha, deepcopy(envelope), delivery, virtual
