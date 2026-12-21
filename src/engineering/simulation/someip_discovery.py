# SPDX-License-Identifier: Apache-2.0
"""Selected loopback SOME/IP discovery consumer; uses existing SD wire codec."""
from dataclasses import dataclass

from .service_someip import MINOR, parse_sd


@dataclass(frozen=True)
class Availability:
    available: bool
    port: int | None
    generation: int


SUBSCRIPTION_STATES = ('NONE', 'ACTIVE', 'LAPSED')
MAX_SUBSCRIPTION_LIFETIME_MS = 2**31 - 1


class Discovery:
    def __init__(self):
        self._tick = 0
        self._expires = 0
        self._port = None
        self._generation = 0
        self._sub_ttl_ms = None
        self._sub_expiry_ms = None
        self._sub_granted_generation = None

    def status(self, now_ms):
        if type(now_ms) is not int or not self._tick <= now_ms < 2**63:
            raise ValueError('monotonic discovery time required')
        self._tick = now_ms
        if now_ms >= self._expires:
            self._port = None
        return Availability(self._port is not None, self._port, self._generation)

    def offer(self, data, now_ms):
        _, kind, ttl, minor, port = parse_sd(data)
        if kind != 1 or minor != MINOR or (ttl and port is None):
            raise ValueError('incompatible offer')
        previous = self.status(now_ms)
        if not ttl:
            self._port = None
            self._expires = now_ms
        else:
            if now_ms + ttl * 1000 >= 2**63:
                raise ValueError('expiry overflow')
            if not previous.available or previous.port != port:
                self._generation += 1
            self._port = port
            self._expires = now_ms + ttl * 1000
        return self.status(now_ms)

    def disconnect(self, now_ms):
        self.status(now_ms)
        self._port = None
        self._expires = now_ms
        return self.status(now_ms)

    def subscribe(self, now_ms, *, ttl_ms):
        """Declare the caller's eventgroup subscription lifetime.

        The grant is bound to the availability generation observed at
        declaration time: a withdrawal followed by a re-offer creates a new
        generation, so the subscription stays LAPSED until it is declared
        again. Offers bound availability only and never extend this window.
        """
        if type(ttl_ms) is not int or not 1 <= ttl_ms <= MAX_SUBSCRIPTION_LIFETIME_MS:
            raise ValueError('invalid subscription lifetime')
        previous = self.status(now_ms)
        if now_ms + ttl_ms >= 2**63:
            raise ValueError('subscription expiry overflow')
        self._sub_ttl_ms = ttl_ms
        self._sub_expiry_ms = now_ms + ttl_ms
        self._sub_granted_generation = previous.generation if previous.available else None
        return self.subscriptions(now_ms)

    def subscriptions(self, now_ms):
        """Report the selected service subscription lifetime and state."""
        status = self.status(now_ms)
        if self._sub_expiry_ms is None:
            state = 'NONE'
        elif now_ms >= self._sub_expiry_ms or not status.available:
            state = 'LAPSED'
        elif self._sub_granted_generation != status.generation:
            state = 'LAPSED'
        else:
            state = 'ACTIVE'
        return {'state': state, 'ttl_ms': self._sub_ttl_ms,
                'expires_ms': self._sub_expiry_ms,
                'generation': status.generation, 'available': status.available}
