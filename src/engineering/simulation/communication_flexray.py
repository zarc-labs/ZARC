# SPDX-License-Identifier: Apache-2.0
"""Bounded FlexRay static-slot observation contract, not a controller or PHY."""
from dataclasses import dataclass
from ._utilities import require_bounded_integer

REPETITIONS = (1, 2, 4, 8, 16, 32, 64)


def integer(value, low, high):
    return require_bounded_integer(value, low, high, 'field range')


@dataclass(frozen=True)
class Slot:
    frame_id: int
    channel: str
    base_cycle: int
    repetition: int
    size: int

    def __post_init__(self):
        integer(self.frame_id, 1, 2047)
        if self.channel not in ('A', 'B') or type(self.channel) is not str:
            raise ValueError('channel')
        if type(self.repetition) is not int or self.repetition not in REPETITIONS:
            raise ValueError('cycle repetition')
        integer(self.base_cycle, 0, self.repetition - 1)
        integer(self.size, 2, 254)
        if self.size % 2:
            raise ValueError('whole payload words required')


class StaticSchedule:
    def __init__(self, slots):
        if type(slots) is not tuple or not 1 <= len(slots) <= 256:
            raise ValueError('bounded slot inventory')
        self._expected = {}
        payload_size = None
        for slot in slots:
            if type(slot) is not Slot:
                raise ValueError('slot type')
            if payload_size is None:
                payload_size = slot.size
            elif slot.size != payload_size:
                raise ValueError('inconsistent static segment payload size')
            for cycle in range(slot.base_cycle, 64, slot.repetition):
                key = (slot.channel, slot.frame_id, cycle)
                if key in self._expected:
                    raise ValueError('overlapping static slot')
                self._expected[key] = slot.size

    def observe(self, channel, frame_id, cycle, payload, *, valid):
        integer(frame_id, 1, 2047)
        integer(cycle, 0, 63)
        if type(channel) is not str or channel not in ('A', 'B'):
            raise ValueError('channel')
        size = self._expected.get((channel, frame_id, cycle))
        if size is None:
            raise ValueError('unallocated slot')
        if valid is not True:
            return None
        if type(payload) is not bytes or len(payload) != size:
            raise ValueError('payload size mismatch')
        return payload


    def review_cycle(self, cycle, frames):
        """Reconcile the selected scheduled channels against one cycle's records.
        
        No missing or invalid observation is promoted to valid data.
        """
        integer(cycle, 0, 63)
        if type(frames) is not tuple or len(frames) > 256:
            raise ValueError('bounded cycle observation inventory')
        expected = {(channel, frame_id) for channel, frame_id, tick in self._expected
                    if tick == cycle}
        seen = {}
        for frame in frames:
            if type(frame) is not tuple or len(frame) != 4:
                raise ValueError('frames[]: invalid cycle frame; expected a 4-tuple of '
                                 '(channel, frame_id, payload, valid)')
            channel, frame_id, payload, valid = frame
            if type(channel) is not str or type(frame_id) is not int or type(valid) is not bool:
                raise ValueError('frames[].channel/frame_id/valid: invalid observation identity; '
                                 'expected a str channel, an int frame_id and a bool valid flag')
            key = channel, frame_id
            if key not in expected or key in seen:
                raise ValueError('unallocated or duplicate cycle frame')
            seen[key] = self.observe(channel, frame_id, cycle, payload, valid=valid)
        return tuple({"channel": channel, "frame_id": frame_id,
                      "status": ("MISSING" if (channel, frame_id) not in seen else
                                 "INVALID" if seen[channel, frame_id] is None else "OBSERVED"),
                      "payload": seen.get((channel, frame_id))}
                     for channel, frame_id in sorted(expected))
