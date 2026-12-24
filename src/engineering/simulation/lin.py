# SPDX-License-Identifier: Apache-2.0
"""Bounded functional LIN reference, without electrical or native timing claims."""
from dataclasses import dataclass
from enum import Enum
from itertools import islice
from ._utilities import require_bounded_integer

MAX_SCHEDULE_SLOTS = 1024


def _bounded_tuple(values, limit, name):
    """Consume at most limit + 1 entries, including for generator inputs."""
    try:
        result = tuple(islice(iter(values), limit + 1))
    except TypeError as exc:
        raise ValueError(f"invalid {name}") from exc
    if len(result) > limit:
        raise ValueError(f"{name} exceeds configured model capacity")
    return result


class ChecksumMode(Enum):
    CLASSIC = "classic"
    ENHANCED = "enhanced"


def _integer(value, low, high, name):
    return require_bounded_integer(value, low, high, f'invalid {name}')



def protected_identifier(frame_id):
    """Return PID for the admitted standard identifiers (0 through 61)."""
    _integer(frame_id, 0, 61, "frame identifier")
    bits = tuple((frame_id >> index) & 1 for index in range(6))
    p0 = bits[0] ^ bits[1] ^ bits[2] ^ bits[4]
    p1 = 1 ^ bits[1] ^ bits[3] ^ bits[4] ^ bits[5]
    return frame_id | (p0 << 6) | (p1 << 7)


@dataclass(frozen=True)
class FrameProfile:
    frame_id: int
    length: int
    checksum_mode: ChecksumMode

    def __post_init__(self):
        protected_identifier(self.frame_id)
        _integer(self.length, 1, 8, "payload length")
        if not isinstance(self.checksum_mode, ChecksumMode):
            raise ValueError("invalid checksum mode")
        if self.frame_id in (60, 61) and (
            self.length != 8 or self.checksum_mode is not ChecksumMode.CLASSIC
        ):
            raise ValueError("diagnostic identifiers require eight bytes and classic checksum")


def _checksum(profile, payload):
    total = (protected_identifier(profile.frame_id)
             if profile.checksum_mode is ChecksumMode.ENHANCED else 0)
    for value in payload:
        total += value
        if total > 255:
            total -= 255
    return 255 - total


def encode_frame(profile, payload):
    """Encode PID, response data and checksum (no break or sync waveform)."""
    if not isinstance(profile, FrameProfile):
        raise ValueError("invalid frame profile")
    if type(payload) is not bytes or len(payload) != profile.length:
        raise ValueError("payload does not match configured length")
    return bytes([protected_identifier(profile.frame_id)]) + payload + bytes([
        _checksum(profile, payload)
    ])


def decode_frame(profile, frame):
    """Reject wrong PID, parity, length or checksum before returning data."""
    if not isinstance(profile, FrameProfile):
        raise ValueError("invalid frame profile")
    if type(frame) is not bytes or len(frame) != profile.length + 2:
        raise ValueError("frame length mismatch")
    if frame[0] != protected_identifier(profile.frame_id):
        raise ValueError("protected identifier mismatch")
    payload = frame[1:-1]
    if frame[-1] != _checksum(profile, payload):
        raise ValueError("checksum mismatch")
    return payload


class SlotStatus(Enum):
    RECEIVED = "received"
    NO_RESPONSE = "no_response"
    INVALID_RESPONSE = "invalid_response"
    LATE_RESPONSE = "late_response"


@dataclass(frozen=True)
class ScheduleSlot:
    profile: FrameProfile
    duration_ns: int

    def __post_init__(self):
        if not isinstance(self.profile, FrameProfile):
            raise ValueError("invalid frame profile")
        _integer(self.duration_ns, 1, 2**63 - 1, "slot duration")


@dataclass(frozen=True)
class SlotResponse:
    arrival_ns: int
    frame: bytes

    def __post_init__(self):
        _integer(self.arrival_ns, 0, 2**63 - 1, "arrival offset")
        if type(self.frame) is not bytes:
            raise ValueError("response must be bytes")


@dataclass(frozen=True)
class SlotResult:
    start_ns: int
    frame_id: int
    status: SlotStatus
    payload: bytes | None


def execute_schedule(slots, responses, start_ns=0):
    """Evaluate one ordered schedule with explicit relative response offsets.

    This is a functional reference, not a bus driver. Responses are supplied by
    the caller; a missing, late or invalid response never yields data. A slot
    occupies its full configured duration even when no response is received.
    The half-open slot interval is [start, start + duration).
    """
    _integer(start_ns, 0, 2**63 - 1, "start time")
    slots = _bounded_tuple(slots, MAX_SCHEDULE_SLOTS, "schedule slots")
    responses = _bounded_tuple(responses, len(slots), "schedule responses")
    if not slots or len(slots) != len(responses):
        raise ValueError("one response entry per nonempty schedule slot required")
    if any(not isinstance(slot, ScheduleSlot) for slot in slots):
        raise ValueError("invalid schedule slot")
    if any(response is not None and not isinstance(response, SlotResponse)
           for response in responses):
        raise ValueError("invalid slot response")
    if start_ns + sum(slot.duration_ns for slot in slots) > 2**63 - 1:
        raise ValueError("schedule time overflow")
    results = []
    time_ns = start_ns
    for slot, response in zip(slots, responses):
        payload = None
        if response is None:
            status = SlotStatus.NO_RESPONSE
        elif response.arrival_ns >= slot.duration_ns:
            status = SlotStatus.LATE_RESPONSE
        else:
            try:
                payload = decode_frame(slot.profile, response.frame)
            except ValueError:
                status = SlotStatus.INVALID_RESPONSE
            else:
                status = SlotStatus.RECEIVED
        results.append(SlotResult(time_ns, slot.profile.frame_id, status, payload))
        time_ns += slot.duration_ns
    return tuple(results)
