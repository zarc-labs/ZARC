# SPDX-License-Identifier: Apache-2.0
"""Bounded redundant-path reference (ZARC-NET-010).

Defines duplicate handling, path availability and delivery guarantees for
redundant network paths, independent of application authority. The reference is
synthetic: it decides only whether a framed message is accepted, dropped as a
duplicate, dropped as stale, or refused because its path is unavailable. It holds
no real transport, measures no latency and grants no path or message authority;
approved path-quality contracts and measured delivery guarantees remain external
obligations.
"""
import re
from collections import Counter

from engineering.services.composition import is_valid_identifier


class PathRejection(ValueError):
    """Refusal tied to the declared path contract, not product authority."""


FRAME_FIELDS = ("path", "epoch", "sequence", "payload")
MAX_PATHS = 32
MAX_SEQUENCE = 2**31 - 1


def _bounded(value):
    return type(value) is str and 0 < len(value) <= 256


class RedundantPathManager:
    """Per-path availability plus duplicate and stale handling, counted."""

    def __init__(self, *, paths, epoch):
        if type(paths) is not tuple or not paths or len(paths) > MAX_PATHS:
            raise PathRejection("paths must be a bounded non-empty tuple")
        if not all(is_valid_identifier(p) for p in paths) or len(set(paths)) != len(paths):
            raise PathRejection("paths must be unique valid identifiers")
        if type(epoch) is not int or not 0 <= epoch <= MAX_SEQUENCE:
            raise PathRejection("epoch must be a bounded integer")
        self._paths = {path: "UP" for path in paths}
        self._epoch = epoch
        self._last_sequence = -1
        self._seen = set()
        self._counts = Counter(accepted=0, duplicates=0, stale=0, refused=0)

    def remove(self, path):
        if path not in self._paths:
            raise PathRejection("unknown path")
        if self._paths[path] != "UP":
            raise PathRejection("path is already unavailable")
        self._paths[path] = "DOWN"

    def restore(self, path):
        if path not in self._paths:
            raise PathRejection("unknown path")
        if self._paths[path] != "DOWN":
            raise PathRejection("path is already available")
        self._paths[path] = "UP"

    def deliver(self, frame):
        from engineering.services.composition import validate_exact_fields
        try:
            validate_exact_fields(frame, FRAME_FIELDS, source="frame")
        except ValueError as rejection:
            raise PathRejection(str(rejection))
        path = frame["path"]
        if path not in self._paths:
            raise PathRejection("frame references an unknown path")
        if type(frame["epoch"]) is not int or type(frame["sequence"]) is not int:
            raise PathRejection("epoch and sequence must be integers")
        if not 0 <= frame["sequence"] <= MAX_SEQUENCE or not _bounded(frame["payload"]):
            raise PathRejection("frame sequence or payload out of bounds")
        if self._paths[path] != "UP":
            self._counts["refused"] += 1
            return {"decision": "REFUSED", "reason": "PATH_UNAVAILABLE",
                    "authority_granted": False}
        if frame["epoch"] < self._epoch:
            self._counts["stale"] += 1
            return {"decision": "STALE", "reason": "STALE_EPOCH", "authority_granted": False}
        if frame["epoch"] > self._epoch:
            self._counts["refused"] += 1
            return {"decision": "REFUSED", "reason": "FUTURE_EPOCH", "authority_granted": False}
        if frame["sequence"] in self._seen:
            self._counts["duplicates"] += 1
            return {"decision": "DUPLICATE", "reason": "SEQUENCE_SEEN", "authority_granted": False}
        if frame["sequence"] <= self._last_sequence:
            self._counts["stale"] += 1
            return {"decision": "STALE", "reason": "SEQUENCE_REPLAY", "authority_granted": False}
        self._seen.add(frame["sequence"])
        self._last_sequence = frame["sequence"]
        self._counts["accepted"] += 1
        return {"decision": "ACCEPTED", "reason": "", "authority_granted": False}

    def report(self):
        return {"schema": "zarc.redundant-path/1", "epoch": self._epoch,
                "paths": {path: self._paths[path] for path in sorted(self._paths)},
                "accepted": self._counts["accepted"], "duplicates": self._counts["duplicates"],
                "stale": self._counts["stale"], "refused": self._counts["refused"],
                "authority_granted": False, "hardware_effect": "NOT RUN", "acceptance": "NOT RUN"}
