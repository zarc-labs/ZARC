"""Metadata-only diagnostic record identity and correlation reconciliation."""
# SPDX-License-Identifier: Apache-2.0
from engineering.local_exchange.serialization import sha256_object
from engineering.services.composition import validate_exact_fields, is_valid_identifier
from engineering.services.deployment import valid_digest

SCHEMA = "zarc.diagnostic-identity/1"
FIELDS = ("schema", "source", "epoch", "monotonic_timestamp_ms", "quality",
          "correlation_id", "build_sha256", "configuration_sha256", "clock_synchronization")


def reconcile_records(records, allocation, *, expected_allocation_sha256):
    if (not isinstance(allocation, dict) or not 1 <= len(allocation) <= 4096
            or not valid_digest(expected_allocation_sha256)
            or sha256_object(allocation) != expected_allocation_sha256):
        raise ValueError("correlation allocation identity mismatch")
    for correlation, sources in allocation.items():
        if (not is_valid_identifier(correlation) or not isinstance(sources, list)
                or not sources or not all(is_valid_identifier(s) for s in sources)
                or len(sources) != len(set(sources))):
            raise ValueError("invalid correlation allocation")
    if not isinstance(records, list) or len(records) > 16384:
        raise ValueError("invalid record inventory")
    seen, groups, timestamps, epochs = set(), {}, {}, {}
    for r in records:
        # Exact allowlist deliberately excludes arbitrary payload and protected fields.
        validate_exact_fields(r, FIELDS)
        if (r["schema"] != SCHEMA
                or not all(is_valid_identifier(r[k]) for k in ("source", "epoch", "correlation_id"))
                or type(r["monotonic_timestamp_ms"]) is not int
                or not 0 <= r["monotonic_timestamp_ms"] < 2**63
                or r["quality"] not in ("VALID", "INVALID", "UNKNOWN", "HISTORICAL")
                or r["clock_synchronization"] not in ("SYNCHRONIZED", "UNAVAILABLE", "UNSYNCHRONIZED")
                or not all(valid_digest(r[k]) for k in ("build_sha256", "configuration_sha256"))):
            raise ValueError("invalid record identity")
        c, s, e = r["correlation_id"], r["source"], r["epoch"]
        if c not in allocation or s not in allocation[c] or (c, s) in seen:
            raise ValueError("unallocated or duplicate correlation")
        clock = (s, e)
        identity = (r["build_sha256"], r["configuration_sha256"])
        if clock in epochs and epochs[clock] != identity:
            raise ValueError("conflicting build or configuration within source epoch")
        epochs[clock] = identity
        if r["monotonic_timestamp_ms"] < timestamps.get(clock, 0):
            raise ValueError("monotonic clock regressed")
        timestamps[clock] = r["monotonic_timestamp_ms"]
        seen.add((c, s))
        groups.setdefault(c, []).append(dict(r))
    result = []
    for c, sources in sorted(allocation.items()):
        rows = groups.get(c, [])
        missing = sorted(set(sources) - {r["source"] for r in rows})
        clock_states = {r["clock_synchronization"] for r in rows}
        sync = ("UNSYNCHRONIZED" if "UNSYNCHRONIZED" in clock_states else
                "UNAVAILABLE" if missing or not rows or "UNAVAILABLE" in clock_states else
                "DECLARED_SYNCHRONIZED")
        result.append({"correlation_id": c, "records": rows, "missing_sources": missing,
                       "complete": not missing,
                       "clock_synchronization": sync,
                       "distributed_time_order_verified": False})
    return {"allocation_sha256": expected_allocation_sha256, "correlations": result,
            "protected_payload_disclosed": False, "acceptance": "NOT RUN"}
