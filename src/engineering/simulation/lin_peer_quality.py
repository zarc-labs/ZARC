# SPDX-License-Identifier: Apache-2.0
"""Selected LIN monitor consuming the existing cluster SlotResult contract."""
from .lin import SlotResult, SlotStatus


class Monitor:
    def __init__(self, maximum_age_ns):
        if type(maximum_age_ns) is not dict or not 1 <= len(maximum_age_ns) <= 62:
            raise ValueError('LIN frame inventory')
        if any(type(k) is not int or not 0 <= k <= 61 or type(v) is not int
               or not 1 <= v < 2**63 for k, v in maximum_age_ns.items()):
            raise ValueError('LIN age configuration')
        self._ages = dict(maximum_age_ns)
        self._values = {}
        self._tick = 0
        self._awake = True
        self._last_start = {}
        self._not_before = 0

    def _time(self, tick):
        if type(tick) is not int or not self._tick <= tick < 2**63:
            raise ValueError('LIN monitor time')
        self._tick = tick

    def observe(self, result, tick):
        if (type(tick) is not int or type(result) is not SlotResult or type(result.frame_id) is not int
                or result.frame_id not in self._ages or type(result.start_ns) is not int
                or not self._not_before <= result.start_ns <= tick or type(result.status) is not SlotStatus
                or result.start_ns <= self._last_start.get(result.frame_id, -1)):
            raise ValueError('unallocated or invalid slot result')
        if result.status is SlotStatus.RECEIVED and (
                type(result.payload) is not bytes or not 1 <= len(result.payload) <= 8):
            raise ValueError('received payload')
        if not self._awake:
            raise ValueError('LIN cluster asleep')
        self._time(tick)
        self._last_start[result.frame_id] = result.start_ns
        if result.status is SlotStatus.RECEIVED:
            self._values[result.frame_id] = (result.start_ns, result.payload)
        else:
            self._values.pop(result.frame_id, None)

    def status(self, frame_id, tick):
        if type(frame_id) is not int or frame_id not in self._ages:
            raise ValueError('unallocated frame')
        self._time(tick)
        value = self._values.get(frame_id)
        if not self._awake or value is None or tick - value[0] >= self._ages[frame_id]:
            return None
        return value[1]

    def sleep(self, tick):
        self._time(tick)
        self._awake = False
        self._not_before = tick
        self._values.clear()

    def wake(self, tick):
        self._time(tick)
        self._awake = True
        self._not_before = tick
        self._values.clear()


def capture(fd, profile, *, start_ns, tick, monitor, timeout=.2):
    """Read one selected encoded LIN response from an allocated raw serial fixture.

    PTY only in the host test; break/sync and electrical timing are not modeled.
    A failed or partial stream read must be followed by owner transport reset.
    """
    import os
    from time import monotonic
    from .communication_uart import read_exact
    from .lin import FrameProfile, decode_frame
    if type(profile) is not FrameProfile or type(monitor) is not Monitor:
        raise ValueError('allocated LIN profile and monitor required')
    if type(timeout) not in (int, float) or not 0 < timeout <= 2:
        raise ValueError('finite fixture timeout required')
    if not os.isatty(fd) or os.get_blocking(fd):
        raise ValueError('allocated nonblocking raw terminal required')
    try:
        raw = read_exact(fd, profile.length + 2, monotonic() + timeout)
    except (TimeoutError, EOFError, OSError):
        monitor.observe(SlotResult(start_ns, profile.frame_id, SlotStatus.NO_RESPONSE, None), tick)
        raise
    try:
        payload = decode_frame(profile, raw)
    except ValueError:
        monitor.observe(SlotResult(start_ns, profile.frame_id, SlotStatus.INVALID_RESPONSE, None), tick)
        raise
    monitor.observe(SlotResult(start_ns, profile.frame_id, SlotStatus.RECEIVED, payload), tick)
    return payload
