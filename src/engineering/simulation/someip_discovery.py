# SPDX-License-Identifier: Apache-2.0
"""Selected loopback SOME/IP discovery consumer; uses existing SD wire codec."""
from dataclasses import dataclass

from .service_someip import MINOR, parse_sd


@dataclass(frozen=True)
class Availability:
    available: bool
    port: int | None
    generation: int


class Discovery:
    def __init__(self):
        self._tick = 0
        self._expires = 0
        self._port = None
        self._generation = 0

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
