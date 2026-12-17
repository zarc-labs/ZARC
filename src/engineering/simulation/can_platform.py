# SPDX-License-Identifier: Apache-2.0
"""Honest SocketCAN platform-capability detection for the simulation fixtures.

CPython's standard-library ``socket`` module provides the Linux
SocketCAN constants (``AF_CAN``, ``CAN_RAW``, ``SOL_CAN_RAW``,
``CAN_ISOTP``, ``CAN_J1939`` ...) only on Linux builds; on other platforms
they are absent, so their presence is interpreter- and platform-specific.
This module is the single seam
that resolves those constants for the fixture modules: callers get the
running interpreter's real value, or an honest typed precondition failure
instead of a bare ``AttributeError``.
"""
import socket

# SocketCAN names the fixture modules may need. Each resolves to the value
# this interpreter's socket module actually provides, or to nothing.
CAN_CAPABILITIES = ('AF_CAN', 'CAN_RAW', 'SOL_CAN_RAW', 'CAN_RAW_FILTER',
                    'CAN_RAW_FD_FRAMES', 'CAN_ISOTP', 'CAN_J1939')


class CanPlatformUnavailable(RuntimeError):
    """Typed precondition failure: a SocketCAN capability is absent here."""

    def __init__(self, capability, message=None):
        self.capability = capability
        detail = (f'{message} (capability {capability} absent '
                  'from this interpreter)') if message else (
                  'SocketCAN capability unavailable on this interpreter: '
                  + capability)
        super().__init__(detail)


def capability(name):
    """Return this interpreter's value for a SocketCAN constant, else None."""
    return getattr(socket, name, None)


def available(*names):
    """Honestly report which of the requested capabilities this host has."""
    return tuple(name for name in names if capability(name) is not None)


def require(name, message=None):
    """Resolve a SocketCAN constant or raise the typed precondition error."""
    value = capability(name)
    if value is None:
        raise CanPlatformUnavailable(name, message)
    return value
