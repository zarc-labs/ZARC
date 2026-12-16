# SPDX-License-Identifier: Apache-2.0
"""Private PTY serial stream fixture using existing local service semantics."""
import os
import select
import struct
from time import monotonic

from .service_ipc import MAX_FRAME, decode, encode, Registry

TIMEOUT = 2


def transfer(fd, data, deadline):
    if type(data) is not bytes or not 1 <= len(data) <= MAX_FRAME + 4:
        raise ValueError('serial write bounds')
    offset = 0
    while offset < len(data):
        remaining = deadline - monotonic()
        if remaining <= 0 or not select.select([], [fd], [], remaining)[1]:
            raise TimeoutError('serial write deadline')
        try:
            count = os.write(fd, data[offset:])
        except BlockingIOError:
            continue
        if not count:
            raise EOFError('serial closed')
        offset += count


def read_exact(fd, length, deadline):
    if type(length) is not int or not 0 <= length <= MAX_FRAME:
        raise ValueError('serial read bounds')
    result = bytearray()
    while len(result) < length:
        remaining = deadline - monotonic()
        if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
            raise TimeoutError('serial read deadline')
        try:
            chunk = os.read(fd, length - len(result))
        except BlockingIOError:
            continue
        if not chunk:
            raise EOFError('serial closed')
        result.extend(chunk)
    return bytes(result)


def receive(fd, deadline):
    length, = struct.unpack('!I', read_exact(fd, 4, deadline))
    if not 1 <= length <= MAX_FRAME:
        raise ValueError('serial frame bounds')
    return decode(read_exact(fd, length, deadline))


def exchange():
    """Only newly allocated private PTY; no physical or console access."""
    import tty
    master, slave = os.openpty()
    try:
        tty.setraw(slave)
        os.set_blocking(master, False)
        os.set_blocking(slave, False)
        registry = Registry()
        deadline = monotonic() + TIMEOUT
        transfer(master, encode({'wire': 1, 'op': 'hello'}), deadline)
        response = {'ok': True, **registry.run(receive(slave, deadline))}
        transfer(slave, encode(response), deadline)
        return receive(master, deadline)
    finally:
        os.close(slave)
        os.close(master)
