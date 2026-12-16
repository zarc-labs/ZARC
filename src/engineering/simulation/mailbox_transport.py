# SPDX-License-Identifier: Apache-2.0
"""Single-owner process-local mailbox reference; hardware provider not implied."""
from collections import deque
from dataclasses import dataclass
from threading import Lock


@dataclass(frozen=True)
class Message:
    epoch: int
    sequence: int
    payload: bytes


class Mailbox:
    def __init__(self, *, capacity, max_bytes):
        if (type(capacity) is not int or not 1 <= capacity <= 32
                or type(max_bytes) is not int or not 1 <= max_bytes <= 4096):
            raise ValueError('mailbox bounds')
        self._capacity, self._max_bytes = capacity, max_bytes
        self._epoch, self._sequence = 1, 0
        self._queue = deque()
        self._lock = Lock()
        self._producer, self._consumer = object(), object()

    def handles(self):
        """Trusted owner distributes opaque capabilities once per generation."""
        with self._lock:
            return self._epoch, self._producer, self._consumer

    def send(self, handle, epoch, payload):
        if type(payload) is not bytes or not 1 <= len(payload) <= self._max_bytes:
            raise ValueError('message bounds')
        with self._lock:
            if handle is not self._producer or type(epoch) is not int or epoch != self._epoch:
                raise ValueError('producer or generation refused')
            if len(self._queue) == self._capacity:
                return 'BUSY'
            self._sequence += 1
            self._queue.append(Message(epoch, self._sequence, payload))
            return 'QUEUED'

    def receive(self, handle, epoch):
        with self._lock:
            if handle is not self._consumer or type(epoch) is not int or epoch != self._epoch:
                raise ValueError('consumer or generation refused')
            return self._queue.popleft() if self._queue else None

    def restart(self):
        """Owner-only lifecycle operation; discard pending old-generation data."""
        with self._lock:
            self._epoch += 1
            self._sequence = 0
            self._queue.clear()
            self._producer, self._consumer = object(), object()
            return self._epoch
