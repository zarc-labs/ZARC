# SPDX-License-Identifier: Apache-2.0
"""Bounded read-only RMC byte stream; no physical GNSS or licensed edition claim."""
import os
import select
import time

from engineering.platform.mobility_formats import inspect_position
from .protocol_admission import BindingProfile, BindingRegistry, BindingRequest

MAX_SENTENCE = 128  # Existing RMC decoder limit, inclusive of CRLF.
MAX_CHUNK = 256
MAX_COUNTER = 2**63 - 1
PROFILE = BindingProfile('nmea.rmc-local-stream', 'RMC-subset-v1', 'host-stream',
                         ('receiver',), ('read-position',), MAX_SENTENCE,
                         'selected-NMEA-style-read-only')
REGISTRY = BindingRegistry((PROFILE,))


class RmcStream:
    """Single-owner receiver. No queued observations or stale partial data across links."""

    def __init__(self):
        self._active = False
        self._generation = 0
        self._sequence = 0
        self._last_ns = None
        self._buffer = bytearray()
        self._discard = False
        self._metrics = dict(accepted=0, invalid=0, oversize=0, partial_discarded=0,
                             high_water_bytes=0)

    def _count(self, key):
        self._metrics[key] = min(MAX_COUNTER, self._metrics[key] + 1)

    def start(self):
        REGISTRY.admit(BindingRequest(PROFILE.id, PROFILE.version, PROFILE.placement,
                                      'receiver', ('read-position',), MAX_SENTENCE))
        if self._active or self._generation >= MAX_COUNTER:
            raise ValueError('stream start not admitted')
        self._generation += 1
        self._active = True
        self._last_ns = None

    def close(self):
        self._require_active()
        if self._buffer or self._discard:
            self._count('partial_discarded')
        self._buffer.clear()
        self._discard = False
        self._active = False
        self._last_ns = None

    def _require_active(self):
        if not self._active:
            raise ValueError('stream unavailable')

    def observe(self):
        return dict(self._metrics, active=self._active, generation=self._generation,
                    sequence=self._sequence, pending_bytes=len(self._buffer),
                    discard_until_newline=self._discard, last_received_ns=self._last_ns)

    def feed(self, chunk, received_ns):
        self._require_active()
        if type(chunk) is not bytes or not 1 <= len(chunk) <= MAX_CHUNK:
            raise ValueError('invalid stream chunk')
        if (type(received_ns) is not int or not 0 <= received_ns <= MAX_COUNTER
                or (self._last_ns is not None and received_ns < self._last_ns)):
            raise ValueError('invalid or backwards capture timestamp')
        self._last_ns = received_ns
        events = []
        for byte in chunk:
            if self._discard:
                if byte == 10:
                    self._discard = False
                continue
            if len(self._buffer) == MAX_SENTENCE:
                self._count('oversize')
                self._buffer.clear()
                self._discard = byte != 10
                continue
            self._buffer.append(byte)
            self._metrics['high_water_bytes'] = max(self._metrics['high_water_bytes'], len(self._buffer))
            if byte != 10:
                continue
            raw = bytes(self._buffer)
            self._buffer.clear()
            try:
                if not raw.endswith(b'\r\n'):
                    raise ValueError('CRLF required')
                report = inspect_position(raw.decode('ascii'))
                if self._sequence >= MAX_COUNTER:
                    raise ValueError('sequence exhausted')
            except (UnicodeDecodeError, ValueError):
                self._count('invalid')
                continue
            self._sequence += 1
            self._count('accepted')
            events.append(dict(report, sequence=self._sequence, generation=self._generation,
                               received_ns=received_ns, capture_clock='HOST_MONOTONIC_NS'))
        return tuple(events)

    def poll(self, fd, timeout=1):
        """Read once from an owner-supplied nonblocking POSIX stream descriptor.

        Capture time is sampled after the read, not a sensor or wire timestamp.
        The caller owns descriptor lifetime and must not concurrently read it.
        """
        self._require_active()
        if os.name != 'posix':
            raise NotImplementedError('POSIX descriptor adapter unavailable')
        if type(fd) is not int or fd < 0 or os.get_blocking(fd):
            raise ValueError('nonblocking descriptor required')
        if type(timeout) not in (float, int) or not 0 < timeout <= 3:
            raise ValueError('invalid bounded timeout')
        ready, _, _ = select.select([fd], [], [], timeout)
        if not ready:
            return 'timeout', ()
        try:
            raw = os.read(fd, MAX_CHUNK)
        except BlockingIOError:
            return 'unavailable', ()
        except OSError:
            self.close()
            raise
        if not raw:
            self.close()
            return 'closed', ()
        return 'received', self.feed(raw, time.monotonic_ns())
