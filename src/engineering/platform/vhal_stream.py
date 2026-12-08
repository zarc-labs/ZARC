"""Bounded read-only VHAL snapshot from one declared elapsed-time epoch."""
import hashlib
import json
import re
from .vhal_observation import AOSP_TAG, PROPERTIES, inspect_observation


def inspect_stream(records, *, release, epoch, now_ns, max_age_ns):
    if release != AOSP_TAG:
        raise ValueError("unsupported property definition release")
    if not isinstance(epoch, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", epoch):
        raise ValueError("invalid declared clock epoch")
    if type(now_ns) is not int or not 0 <= now_ns < 2**63:
        raise ValueError("invalid snapshot time")
    if type(max_age_ns) is not int or not 0 <= max_age_ns < 2**63:
        raise ValueError("invalid freshness limit")
    if not isinstance(records, list) or len(records) > 256:
        raise ValueError("invalid record collection")
    latest = {}
    for record in records:
        observation = inspect_observation(record, release=release)
        prop, timestamp = observation["property_id"], observation["timestamp_ns"]
        if timestamp > now_ns:
            raise ValueError("future timestamp")
        if prop in latest and timestamp <= latest[prop]["timestamp_ns"]:
            raise ValueError("duplicate or regressing property timestamp")
        latest[prop] = observation
    snapshot = {}
    for prop, (name, unit) in sorted(PROPERTIES.items()):
        observed = latest.get(prop)
        age = None if observed is None else now_ns - observed["timestamp_ns"]
        status = ("MISSING" if observed is None else "STALE" if age > max_age_ns else observed["status"])
        snapshot[name] = {"property_id": prop, "unit": unit, "status": status,
                          "timestamp_ns": None if observed is None else observed["timestamp_ns"],
                          "age_ns": age, "value": observed["value"] if status == "AVAILABLE" else None}
    report = {"schema": "zarc.vhal-snapshot.v1", "release": release, "declared_epoch": epoch,
              "now_ns": now_ns, "max_age_ns": max_age_ns, "record_count": len(records),
              "input_sha256": hashlib.sha256(json.dumps(records, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest(),
              "properties": snapshot, "control_authority": False, "clock_authentication": "NOT RUN",
              "native_interoperability": "NOT RUN", "acceptance": "NOT RUN"}
    return report
