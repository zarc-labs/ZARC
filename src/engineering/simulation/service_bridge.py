# SPDX-License-Identifier: Apache-2.0
"""Bounded one-client shared-memory service bridge to a loopback HTTP authority."""
from multiprocessing.shared_memory import SharedMemory
from struct import Struct

from .service_ipc import Client, MAX_FRAME, decode, encode
from .service_web import HTTPAdapter

HEADER = Struct('!QI')
SLOT = HEADER.size + MAX_FRAME
SIZE = SLOT * 2


def write_slot(memory, offset, sequence, value):
    body = encode(value)[4:]
    memory.buf[offset + HEADER.size:offset + HEADER.size + len(body)] = body
    memory.buf[offset:offset + HEADER.size] = HEADER.pack(sequence, len(body))


def read_slot(memory, offset, sequence):
    actual, length = HEADER.unpack(bytes(memory.buf[offset:offset + HEADER.size]))
    if actual != sequence or not 1 <= length <= MAX_FRAME:
        raise ValueError('invalid mailbox sequence or size')
    return decode(bytes(memory.buf[offset + HEADER.size:offset + HEADER.size + length]))


def serve_mailbox(handle, port, request, response, ready, stop):
    """Use owner-supplied handles only; no remote discovery or permissions."""
    memory = SharedMemory(name=handle)
    authority = HTTPAdapter(port)
    sequence = 0
    try:
        if memory.size != SIZE:
            raise ValueError('unexpected mailbox size')
        ready.set()
        for _ in range(1000):
            if stop.is_set():
                return
            if not request.wait(.1):
                continue
            request.clear()
            if stop.is_set():
                return
            sequence += 1
            try:
                message = read_slot(memory, 0, sequence)
                if type(message.get('wire')) is not int or message['wire'] != 1:
                    value = {'ok': False, 'error': 'request refused'}
                else:
                    value = authority.exchange(message)
            except (ValueError, KeyError, TypeError, RecursionError, OSError):
                value = {'ok': False, 'error': 'bridge refused; authority outcome unknown'}
            write_slot(memory, SLOT, sequence, value)
            response.set()
    finally:
        memory.close()


class MailboxAdapter(Client):
    """One trusted caller, one outstanding request; failed session is not reused."""
    def __init__(self, memory, request, response, timeout=4):
        super().__init__()
        if memory.size != SIZE or not 0 < timeout <= 5:
            raise ValueError('mailbox allocation')
        self.memory, self.request_event, self.response_event = memory, request, response
        self.timeout, self.sequence, self.failed = timeout, 0, False

    def exchange(self, request):
        if self.failed or self.sequence >= 1000:
            raise RuntimeError('mailbox session unavailable')
        next_sequence = self.sequence + 1
        write_slot(self.memory, 0, next_sequence, request)
        self.sequence = next_sequence
        self.response_event.clear()
        self.request_event.set()
        if not self.response_event.wait(self.timeout):
            self.failed = True
            raise TimeoutError('mailbox deadline; outcome unknown')
        try:
            result = read_slot(self.memory, SLOT, next_sequence)
        except (ValueError, RecursionError):
            self.failed = True
            raise
        if result.get('error') == 'bridge refused; authority outcome unknown':
            self.failed = True
        return result
