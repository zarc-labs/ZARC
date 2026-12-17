# SPDX-License-Identifier: Apache-2.0
"""Honest SocketCAN platform-capability detection for the simulation fixtures.

Whether the standard-library ``socket`` module defines the SocketCAN
constants (``AF_CAN``, ``CAN_RAW``, ``SOL_CAN_RAW``, ``CAN_ISOTP``,
``CAN_J1939`` ...) is a property of the running platform, not of the
stdlib: CPython includes ``<linux/can.h>`` on Linux builds
(``Modules/socketmodule.h``, ``HAVE_LINUX_CAN_H`` guard, and ``undef``s
``AF_CAN`` otherwise) and exposes those constants natively there, while
Windows builds never define them. This module is the single seam that
resolves those constants for the fixture modules: callers get the running
interpreter's real value, or an honest typed precondition failure instead
of a bare ``AttributeError``. The seam only ever probes the real stdlib
module with ``getattr``; it never fabricates, patches or substitutes
attributes, and ``probe_socket`` additionally verifies real kernel support
wherever defined constants alone cannot prove it.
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
        detail = (f'{message} (capability {capability} unavailable '
                  'on this platform)') if message else (
                  'SocketCAN capability unavailable on this platform: '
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


def probe_socket(family, sock_type, protocol, *,
                 capability_name='AF_CAN', message=None, factory=None):
    """Probe real kernel support by creating one SocketCAN socket.

    Defined constants are not proof of capability: a kernel without CAN
    support can still expose ``AF_CAN`` and make ``socket(AF_CAN, ...)``
    fail. The refusal is converted into the typed precondition error with
    the original ``OSError`` chained as its cause, so fixtures never leak a
    bare ``OSError``. ``factory`` injects a test double; the default reads
    the constructor from this module's ``socket`` at call time.
    """
    if factory is None:
        factory = socket.socket
    try:
        return factory(family, sock_type, protocol)
    except OSError as exc:
        raise CanPlatformUnavailable(capability_name, message) from exc
