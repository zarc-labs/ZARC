"""Network-blocking guard for offline H0 execution."""

from __future__ import annotations

import socket
import threading
from contextlib import contextmanager
from typing import Iterator

# The guard replaces the process-wide `socket.socket` factory, so it is process-wide
# by construction: a thread the guarded code starts inherits it, which is what makes
# "no network was attempted" a claim about the run rather than about one call stack.
# It is therefore shared state and needs two properties the first implementation
# lacked (PRD-204).
#
#   1. Re-entrancy. The old body did `original = socket.socket; socket.socket =
#      blocked; ... finally: socket.socket = original`. A nested use captured the
#      outer scope's `blocked` closure as its "original", so whenever the two windows
#      did not close in strict last-in-first-out order - the normal case for the
#      concurrent producers this package supports - the last restore re-installed a
#      closure whose record was already gone and left the process permanently blocked.
#      A depth count installs the saved factory only on the 0 -> 1 transition and
#      restores it only on the 1 -> 0 transition, so ordering cannot strand it.
#   2. Attribution. Each scope kept its own counter, so an attempt made inside an
#      inner window never appeared in the outer record and the outer could report
#      `network_attempts: 0` while a socket was in fact attempted. Attempts now
#      increment every open record, innermost and outermost alike.
#
# A lock covers the transitions because two threads entering at once otherwise race
# on the depth and on the saved factory.
_LOCK = threading.Lock()
_DEPTH = 0
_ORIGINAL_SOCKET = None
_RECORDS: list = []


class NetworkBlockedError(RuntimeError):
    pass


def _blocked(*args, **kwargs):
    """Refuse a socket construction and charge every open guard record for it."""
    with _LOCK:
        for record in _RECORDS:
            record["network_attempts"] += 1
    raise NetworkBlockedError("network access is blocked during H0 execution")


def blocked_depth() -> int:
    """How many `network_blocked()` windows are open right now; 0 means not offline."""
    with _LOCK:
        return _DEPTH


@contextmanager
def network_blocked() -> Iterator[dict]:
    """Block socket creation and count attempts for the evidence record.

    Re-entrant and nestable: the record's `guard_depth` says which nesting level this
    scope opened at, `network_attempts` counts every attempt made while it is open
    (including attempts made by an inner scope or another thread), and leaving any
    scope other than the outermost leaves the guard installed rather than restoring a
    captured closure. The context manager is single-use, like any generator-based
    context, and is not re-entrant on one object: call it again for a nested window.
    """
    global _DEPTH, _ORIGINAL_SOCKET
    record = {"network_attempts": 0, "guard_depth": 0}
    with _LOCK:
        if _DEPTH == 0:
            _ORIGINAL_SOCKET = socket.socket
        socket.socket = _blocked  # type: ignore[assignment]
        _DEPTH += 1
        record["guard_depth"] = _DEPTH
        _RECORDS.append(record)
    try:
        yield record
    finally:
        with _LOCK:
            # Identity, not equality: two scopes can hold records with the same
            # contents, and dict comparison would drop the wrong one.
            for index in range(len(_RECORDS) - 1, -1, -1):
                if _RECORDS[index] is record:
                    del _RECORDS[index]
                    break
            _DEPTH -= 1
            if _DEPTH == 0:
                socket.socket = _ORIGINAL_SOCKET  # type: ignore[assignment]
                _ORIGINAL_SOCKET = None
