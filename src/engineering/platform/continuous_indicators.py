# SPDX-License-Identifier: MIT
"""Streaming comparison of allocated indicators for a complete campaign window."""
import hashlib
import json


def canonical_row(row):
    return json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii") + b"\n"


def compare_stream(plan, rows, *, start, stop, expected_sha256):
    """One sample per configured interval per domain, paired with an independent sample.

    Sequence indexes identify half-open time slots. Rows may interleave
    domains but must be in sequence order per domain. Bounded state per
    domain, regardless of campaign duration. Missing data, stale readings,
    counter losses or excessive disagreement cannot yield PASS.
    """
    from .physical_campaign import digest, exact, identity, integer, require
    require(digest(expected_sha256), "indicator trace digest required")
    require(integer(start) and integer(stop) and start < stop, "invalid indicator window")
    active = {key: allocation for key, allocation in plan.items() if allocation["allocated"] is True}
    require(bool(active), "no allocated indicators")
    results = {}
    for key, allocation in active.items():
        interval = allocation["interval_ns"]
        require(integer(interval, 1) and integer(allocation["tolerance"])
                and identity(allocation["owner"]) and identity(allocation["unit"]),
                "invalid indicator allocation")
        results[key] = {"expected": (stop-start+interval-1)//interval,
                        "received": 0, "invalid": 0, "mismatched": 0,
                        "loss_reports": 0, "max_difference": None}
    trace = hashlib.sha256()
    for row in rows:
        require(isinstance(row, dict), "invalid indicator row")
        key = row.get("domain")
        require(isinstance(key, str) and key in active, "unallocated indicator")
        state, allocation = results[key], active[key]
        sequence = row.get("sequence")
        require(integer(sequence) and sequence == state["received"]
                and sequence < state["expected"], "missing or extra indicator sample")
        slot_start = start + sequence*allocation["interval_ns"]
        slot_stop = min(stop, slot_start+allocation["interval_ns"])
        require(integer(row.get("timestamp_ns")) and slot_start <= row["timestamp_ns"] < slot_stop,
                "indicator outside allocated slot")
        require(row.get("owner") == allocation["owner"] and row.get("unit") == allocation["unit"]
                and digest(row.get("source_sha256")) and integer(row.get("drops")),
                "invalid indicator provenance or loss accounting")
        fields = {"domain", "sequence", "timestamp_ns", "owner", "unit", "source_sha256",
                  "drops", "validity"}
        state["received"] += 1
        state["loss_reports"] += row["drops"] != 0
        if row.get("validity") == "VALID":
            exact(row, fields | {"independent_timestamp_ns", "independent_sha256", "value", "independent_value"})
            require(integer(row["independent_timestamp_ns"])
                    and slot_start <= row["independent_timestamp_ns"] < slot_stop
                    and digest(row["independent_sha256"])
                    and row["source_sha256"] != row["independent_sha256"]
                    and integer(row["value"]) and integer(row["independent_value"]),
                    "invalid independent indicator observation")
            difference = abs(row["value"]-row["independent_value"])
            state["mismatched"] += difference > allocation["tolerance"]
            state["max_difference"] = max(state["max_difference"] or 0, difference)
        else:
            exact(row, fields | {"reason"})
            require(row.get("validity") in ("UNAVAILABLE", "STALE", "INVALID", "UNKNOWN")
                    and isinstance(row["reason"], str) and 0 < len(row["reason"].strip()) <= 1024,
                    "invalid unavailable indicator reason")
            state["invalid"] += 1
        trace.update(canonical_row(row))
    require(trace.hexdigest() == expected_sha256, "indicator trace identity mismatch")
    for state in results.values():
        state["result"] = "PASS" if (state["received"] == state["expected"]
            and not (state["invalid"] or state["mismatched"] or state["loss_reports"])) else "HOLD"
    return {"domains": results,
            "result": "PASS" if all(r["result"] == "PASS" for r in results.values()) else "HOLD",
            "acceptance": "NOT RUN"}
