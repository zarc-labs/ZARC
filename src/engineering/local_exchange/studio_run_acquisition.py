# SPDX-License-Identifier: Apache-2.0
"""Bounded, run-scoped observation registry for local SIL providers.

Arrival order is not a synchronized provider clock. This registry neither
opens external interfaces nor authenticates an observation's producer.
"""
from copy import deepcopy
import json
import re
from threading import RLock

IDENTITY = re.compile(r"[A-Za-z0-9_.-]{1,80}")


def _identity(value):
    return type(value) is str and IDENTITY.fullmatch(value) is not None


def _counter(value):
    return type(value) is int and 0 <= value < 2**63


class RunAcquisition:
    """Retain observations without eviction or silent sequence loss."""

    def __init__(self, run_id, sources, *, maximum_records=4096, maximum_bytes=8*1024*1024):
        if (not _identity(run_id) or type(sources) is not dict or not 1 <= len(sources) <= 64
                or any(not _identity(source) or not _identity(clock)
                       for source, clock in sources.items())
                or type(maximum_records) is not int or not 1 <= maximum_records <= 100000
                or type(maximum_bytes) is not int or not 1 <= maximum_bytes <= 64*1024*1024):
            raise ValueError("Invalid acquisition configuration")
        self._run_id = run_id
        self._sources = {source: {"clock_domain": clock, "state": "OPEN",
                                 "next_sequence": 0, "last_source_ns": None}
                         for source, clock in sources.items()}
        self._maximum_records = maximum_records
        self._maximum_bytes = maximum_bytes
        self._bytes = 0
        self._rows = []
        self._state = "OPEN"
        self._lock = RLock()

    def append(self, source, sequence, source_ns, payload):
        """Admit one JSON object. None timestamp means no provider timestamp."""
        if (not _identity(source) or not _counter(sequence)
                or source_ns is not None and not _counter(source_ns)
                or type(payload) is not dict):
            raise ValueError("Invalid acquisition observation")
        # Serialize first to validate and isolate the caller's mutable object.
        try:
            raw = json.dumps(payload, allow_nan=False, sort_keys=True,
                             separators=(",", ":"), ensure_ascii=True).encode("ascii")
            copy = json.loads(raw)
        except (ValueError, TypeError, RecursionError) as error:
            raise ValueError("Invalid acquisition payload") from error
        if len(raw) > 65536:
            raise ValueError("Oversized acquisition payload")
        with self._lock:
            node = self._sources.get(source)
            if (self._state != "OPEN" or node is None or node["state"] != "OPEN"
                    or sequence != node["next_sequence"]
                    or (source_ns is not None and node["last_source_ns"] is not None
                        and source_ns < node["last_source_ns"])):
                raise ValueError("Unexpected acquisition source, sequence or clock")
            if len(self._rows) >= self._maximum_records or self._bytes + len(raw) > self._maximum_bytes:
                self._state = "STALE"
                raise ValueError("Acquisition capacity exceeded; run is stale")
            self._rows.append({"run_id": self._run_id, "source": source,
                               "clock_domain": node["clock_domain"], "sequence": sequence,
                               "source_ns": source_ns, "arrival_ordinal": len(self._rows),
                               "payload": copy})
            self._bytes += len(raw)
            node["next_sequence"] += 1
            if source_ns is not None:
                node["last_source_ns"] = source_ns

    def complete_source(self, source):
        with self._lock:
            node = self._sources.get(source) if _identity(source) else None
            if (self._state != "OPEN" or node is None or node["state"] != "OPEN"
                    or node["next_sequence"] == 0):
                raise ValueError("Cannot complete acquisition source")
            node["state"] = "COMPLETE"

    def finish(self):
        with self._lock:
            if self._state != "OPEN":
                raise ValueError("Acquisition is not open")
            if any(node["state"] != "COMPLETE" for node in self._sources.values()):
                self._state = "STALE"
                raise ValueError("Incomplete acquisition source inventory")
            self._state = "HISTORICAL"

    def fail(self):
        """Invalidate an open run after disconnect, cancellation or failure."""
        with self._lock:
            if self._state == "HISTORICAL":
                raise ValueError("Completed acquisition cannot be invalidated")
            self._state = "STALE"

    def snapshot(self):
        with self._lock:
            return deepcopy({"schema": "zarc.studio-run-acquisition/1",
                             "run_id": self._run_id, "freshness": self._state,
                             "sources": self._sources, "observations": self._rows,
                             "retained_payload_bytes": self._bytes,
                             "maximum_payload_bytes": self._maximum_bytes,
                             "maximum_records": self._maximum_records,
                             "cross_clock_order": "NOT ASSERTED",
                             "source_authentication": "NOT VERIFIED",
                             "acceptance": "NOT RUN", "reverse_authority": False})
