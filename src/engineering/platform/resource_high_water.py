# SPDX-License-Identifier: MIT
"""Streaming cumulative resource-peak reconciliation for a fixed campaign epoch."""
import hashlib
from .continuous_indicators import canonical_row


def reconcile(allocations, summaries, rows, *, start, stop, interval, epoch, expected_sha256,
              expected_sources=None):
    """Check all allocated resources in every slot and a terminal snapshot.

    Inputs are cumulative high-water counters, not periodic point samples.
    The collector must cover every mutation and latch resets or loss. The
    verifier checks evidence consistency, not physical provenance.
    """
    from .physical_campaign import digest, exact, identity, integer, require
    require(integer(start) and integer(stop) and start < stop and integer(interval, 1)
            and integer(epoch, 1) and digest(expected_sha256), "invalid resource trace binding")
    require(isinstance(allocations, dict) and 1 <= len(allocations) <= 4096,
            "invalid resource allocation")
    exact(summaries, allocations)
    if expected_sources is not None:
        exact(expected_sources, allocations)
        require(all(digest(value) for value in expected_sources.values()), "invalid reviewed resource source")
    slots = (stop-start+interval-1)//interval
    state = {}
    for key, capacity in allocations.items():
        require(identity(key) and integer(capacity, 1)
                and integer(summaries[key]), "invalid resource allocation or summary")
        state[key] = {"received": 0, "peak": 0, "loss": False, "terminal": False}
    trace = hashlib.sha256()
    for row in rows:
        exact(row, ("resource", "sequence", "timestamp_ns", "epoch", "capacity",
                    "current", "peak", "drops", "source_sha256"))
        key = row["resource"]
        require(isinstance(key, str) and key in state, "unallocated resource")
        item = state[key]
        sequence = row["sequence"]
        require(integer(sequence) and sequence == item["received"] and sequence <= slots
                and integer(row["timestamp_ns"]) and integer(row["epoch"], 1)
                and row["epoch"] == epoch and integer(row["capacity"], 1)
                and row["capacity"] == allocations[key], "resource sequence, epoch or capacity mismatch")
        if sequence == slots:
            require(row["timestamp_ns"] == stop, "terminal resource snapshot required")
            item["terminal"] = True
        else:
            slot_start = start+sequence*interval
            require(slot_start <= row["timestamp_ns"] < min(slot_start+interval, stop),
                    "resource observation outside slot")
        require(integer(row["current"]) and integer(row["peak"])
                and item["peak"] <= row["peak"] and row["current"] <= row["peak"]
                and integer(row["drops"]) and digest(row["source_sha256"]),
                "invalid or reset resource high-water counter")
        if expected_sources is not None:
            require(row["source_sha256"] == expected_sources[key], "resource source differs from reviewed allocation")
        item["received"] += 1
        item["peak"] = row["peak"]
        item["loss"] |= row["drops"] != 0
        trace.update(canonical_row(row))
    require(trace.hexdigest() == expected_sha256, "resource trace identity mismatch")
    for key, item in state.items():
        item["result"] = "PASS" if (item["received"] == slots+1 and item["terminal"]
            and not item["loss"] and item["peak"] == summaries[key]
            and item["peak"] <= allocations[key]) else "HOLD"
    source_binding = "NOT ASSESSED"
    if expected_sources is not None:
        source_binding = ("MATCHED REVIEWED SOURCE PINS"
                          if all(item["received"] == slots+1 and not item["loss"] for item in state.values())
                          else "INCOMPLETE")
    return {"resources": state, "expected_per_resource": slots+1,
            "result": "PASS" if all(item["result"] == "PASS" for item in state.values()) else "HOLD",
            "source_binding": source_binding,
            "acceptance": "NOT RUN"}
