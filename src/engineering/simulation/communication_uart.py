# SPDX-License-Identifier: Apache-2.0
"""Private PTY serial stream fixture using existing local service semantics."""
import os
import select
import struct
from time import monotonic

from .service_ipc import MAX_FRAME, decode, encode, Registry, IncarnationEndpoint, IncarnationClient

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


RELEASE_SCHEMA = 'zarc.uart-port-release/1'
BUFFER_LIFECYCLE = ('UNALLOCATED', 'ALLOCATED', 'BOUND', 'RELEASED')


class PortConflictError(RuntimeError):
    """A second claimant conflicts with exclusive peripheral ownership."""


def _label(value):
    return (type(value) is str and 1 <= len(value) <= 64 and
            value == value.strip() and not any(character.isspace() for character in value))


class ExclusivePort:
    """Exclusive ownership, callback arbitration and buffer lifecycle guard.

    One live claim per peripheral: a second claimant raises PortConflictError,
    so conflicting callback registrations cannot share a port. The selected
    driver API is declared per claim and never qualified here — native driver
    support remains a physical gate outside this fixture. Exiting the claim
    verifies the buffer lifecycle: outstanding buffers and any registered
    callback are recovered and released, and the recovery report is retained.
    """

    _claims = {}

    def __init__(self, peripheral, driver_api):
        if not _label(peripheral) or not _label(driver_api):
            raise ValueError('invalid port claim labels')
        self.peripheral = peripheral
        self.driver_api = driver_api
        self._buffers = {}
        self._callback = None
        self.last_report = None

    def __enter__(self):
        if self.peripheral in ExclusivePort._claims:
            raise PortConflictError('exclusive peripheral ownership held by another claimant')
        ExclusivePort._claims[self.peripheral] = self
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.last_report = self.release()
        return False

    def register_callback(self, callback):
        if not callable(callback):
            raise ValueError('callback must be callable')
        if self._callback is not None:
            raise PortConflictError('conflicting callback registration on an owned port')
        self._callback = callback

    def unregister_callback(self):
        self._callback = None

    def allocate(self, name):
        if not _label(name):
            raise ValueError('invalid buffer name')
        if name in self._buffers:
            raise ValueError('duplicate buffer allocation')
        self._buffers[name] = 'ALLOCATED'
        return name

    def _transition(self, name, target):
        if name not in self._buffers:
            raise ValueError('buffer was never allocated')
        if self._buffers[name] != target[0]:
            raise ValueError('invalid buffer lifecycle transition')
        self._buffers[name] = target[1]

    def bind(self, name):
        self._transition(name, ('ALLOCATED', 'BOUND'))

    def release_buffer(self, name):
        if name not in self._buffers:
            raise ValueError('buffer was never allocated')
        if self._buffers[name] not in ('ALLOCATED', 'BOUND'):
            raise ValueError('invalid buffer lifecycle transition')
        self._buffers[name] = 'RELEASED'

    def release(self):
        """Recover any outstanding buffers or callbacks and drop the claim."""
        ExclusivePort._claims.pop(self.peripheral, None)
        recovered = sorted(name for name, state in self._buffers.items() if state != 'RELEASED')
        for name in recovered:
            self._buffers[name] = 'RELEASED'
        callback_dropped = self._callback is not None
        self._callback = None
        return {'schema': RELEASE_SCHEMA,
                'peripheral': self.peripheral,
                'driver_api': self.driver_api,
                'driver_api_qualification': 'NOT VERIFIED — native driver support unproven',
                'buffer_lifecycle': dict(self._buffers),
                'recovered_buffers': recovered,
                'callback_dropped': callback_dropped,
                'state': 'RECOVERED' if recovered or callback_dropped else 'RELEASED',
                'physical_peripheral_ownership': 'NOT VERIFIED — fixture claim only',
                'console_separation': 'NOT EXERCISED — no console device in this fixture',
                'acceptance': 'NOT RUN'}


def guarded_exchange(peripheral, driver_api):
    """Run the private-PTY exchange under an exclusive port claim."""
    port = ExclusivePort(peripheral, driver_api)
    with port:
        payload = exchange()
    return {'payload': payload, 'release': port.last_report}


class PrivateUartAdapter(IncarnationClient):
    """Bounded service exchange over a newly allocated private POSIX PTY.

    The provider and the client use the same framing as other service
    bindings; no physical serial port or console is opened.
    """
    def __init__(self):
        super().__init__()
        import tty
        self._master, self._slave = os.openpty()
        try:
            tty.setraw(self._slave)
            os.set_blocking(self._master, False)
            os.set_blocking(self._slave, False)
        except BaseException:
            self.close()
            raise
        self._endpoint = IncarnationEndpoint()

    def close(self):
        for name in ("_slave", "_master"):
            fd = getattr(self, name, None)
            if fd is not None:
                setattr(self, name, None)
                os.close(fd)
        self.epoch = self.incarnation = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _exchange(self, request):
        if self._master is None or self._slave is None:
            raise RuntimeError("private UART link has been closed")
        deadline = monotonic() + TIMEOUT
        from concurrent.futures import ThreadPoolExecutor

        def peer():
            try:
                result = self._endpoint.run(receive(self._slave, deadline))
            except (ValueError, UnicodeError, RecursionError):
                result = self._endpoint.refuse()
            transfer(self._slave, encode(result), deadline)

        try:
            raw = encode(request)
            # A PTY buffer may be smaller than the selected maximum frame.
            # Read and write concurrently within the same absolute deadline.
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(peer)
                transfer(self._master, raw, deadline)
                result = receive(self._master, deadline)
                future.result()
                return result
        except BaseException:
            self.close()
            raise
