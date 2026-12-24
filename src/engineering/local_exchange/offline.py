"""Network-blocking guard for offline H0 execution."""

from __future__ import annotations

import socket
from contextlib import contextmanager
from typing import Iterator


class NetworkBlockedError(RuntimeError):
    pass


class _BlockedSocket:
    def __init__(self, *args, **kwargs):  # no docstring: the constructor raises immediately
        raise NetworkBlockedError("network access is blocked during H0 execution")


@contextmanager
def network_blocked() -> Iterator[dict]:
    """Block socket creation and count attempts for the evidence record."""
    record = {"network_attempts": 0}
    original = socket.socket

    def blocked(*args, **kwargs):
        record["network_attempts"] += 1
        raise NetworkBlockedError("network access is blocked during H0 execution")

    socket.socket = blocked  # type: ignore[assignment]
    try:
        yield record
    finally:
        socket.socket = original  # type: ignore[assignment]
