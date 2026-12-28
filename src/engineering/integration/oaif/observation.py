# SPDX-License-Identifier: Apache-2.0
"""Draft OAIF observation handling: typed admission, clock mapping, freshness,
and explicit stream sequencing.

These adapters model the OAIF review profiles ``draft.oaif.observation/1`` and
``draft.oaif.observation-envelope/1`` as pure-Python, strict-type checks on
parsed values. They are DRAFT and NON-NORMATIVE: admission here conveys no
authority, changes no consumer authority state, proves no freshness of its own,
and establishes no clock trust from a label. Booleans are never integers.
Records are never mutated.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, replace

MAX_INTEGER = 2**53 - 1
MAX_VALUE_PPM = 1_000_000
MAX_UNCERTAINTY_US = 2**32 - 1
#: The width the native runtime actually carries for an observation stamp:
#: `src/runtime/core/include/zarc/core.h:52` declares `uint32_t epoch, sequence, timestamp_ms`.
#: A host-side age computed inside this domain cannot distinguish a real interval from one that
#: wrapped at the modulus, which is why `classify_freshness` refuses to name a verdict there.
NATIVE_TIMESTAMP_MS_MODULUS = 2**32

OBSERVATION_CONTRACT = "draft.oaif.observation/1"
ENVELOPE_CONTRACT = "draft.oaif.observation-envelope/1"
ENVELOPE_REVISION = "1.0.0"

_IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9._-]{0,63}")

_OBSERVATION_REQUIRED = {
    "contract", "major", "minor", "producer", "epoch", "sequence",
    "clock_domain", "timestamp_ms", "quality", "status", "unit", "mandatory",
}
_OBSERVATION_OPTIONAL = {"uncertainty_us", "value_ppm", "optional"}

# Envelope identity fields, in the order used for sequencing-context identity.
IDENTITY_FIELDS = (
    "producer", "stream", "quantity", "build", "configuration", "epoch",
    "clock_domain",
)
_ENVELOPE_REQUIRED = {
    "contract", "revision", "producer", "stream", "quantity", "build",
    "configuration", "epoch", "clock_domain", "sequence", "clock", "status",
    "unit",
}
_ENVELOPE_OPTIONAL = {"correlation", "value_ppm"}


def _identifier(value) -> bool:
    return isinstance(value, str) and _IDENTIFIER.fullmatch(value) is not None


def _integer(value, maximum: int) -> bool:
    """Accept nonnegative mathematical integers within ``maximum``.

    Booleans are not integers. A finite float that is exactly integral and in
    range is accepted, mirroring the OAIF review validator's parsed-value rule;
    a fractional float is refused.
    """
    if type(value) is int:
        return 0 <= value <= maximum
    if type(value) is float and math.isfinite(value) and value.is_integer():
        return 0 <= value <= maximum
    return False


def admit_observation(record) -> bool:
    """Admit a parsed ``draft.oaif.observation/1`` record, or refuse it."""
    if not isinstance(record, dict):
        return False
    if not _OBSERVATION_REQUIRED <= record.keys() <= _OBSERVATION_REQUIRED | _OBSERVATION_OPTIONAL:
        return False
    if (record["contract"] != OBSERVATION_CONTRACT
            or not _integer(record["major"], 1) or record["major"] != 1
            or not _integer(record["minor"], 0) or record["minor"] != 0):
        return False
    if not all(_identifier(record[key]) for key in ("producer", "epoch", "clock_domain")):
        return False
    if not all(_integer(record[key], MAX_INTEGER) for key in ("sequence", "timestamp_ms")):
        return False
    if record["quality"] == "synchronized":
        if not _integer(record.get("uncertainty_us"), MAX_UNCERTAINTY_US):
            return False
    elif record["quality"] != "local" or "uncertainty_us" in record:
        return False
    if record["unit"] != "1" or record["mandatory"] != []:
        return False
    if "optional" in record and not isinstance(record["optional"], dict):
        return False
    if record["status"] == "available":
        return _integer(record.get("value_ppm"), MAX_VALUE_PPM)
    return record["status"] == "unavailable" and "value_ppm" not in record


def _valid_clock(clock) -> bool:
    if not isinstance(clock, dict):
        return False
    quality = clock.get("quality")
    if quality == "lost":
        return set(clock) == {"quality"}
    if quality == "local":
        return set(clock) == {"quality", "timestamp_ms"} and _integer(clock["timestamp_ms"], MAX_INTEGER)
    return (quality in ("synchronized", "holdover")
            and set(clock) == {"quality", "timestamp_ms", "uncertainty_us"}
            and _integer(clock["timestamp_ms"], MAX_INTEGER)
            # One field name, one ceiling. `admit_observation` bounds `uncertainty_us` with
            # MAX_UNCERTAINTY_US at :80; this envelope path used to bound the same field name with
            # MAX_INTEGER, 2**8 wider, so `uncertainty_us = 2**40` was refused on a
            # `draft.oaif.observation/1` record and admitted on a
            # `draft.oaif.observation-envelope/1` clock. Tightening the envelope to the
            # observation ceiling removes the divergence in the fail-closed direction and is what
            # `project_clock` now returns ``None`` for. `timestamp_ms` keeps MAX_INTEGER: it is a
            # host-supplied epoch millisecond stamp, not an uncertainty, and is a different domain
            # (see NATIVE_TIMESTAMP_MS_MODULUS for the width the native field carries).
            and _integer(clock["uncertainty_us"], MAX_UNCERTAINTY_US))


def admit_envelope(record) -> bool:
    """Admit a parsed ``draft.oaif.observation-envelope/1`` record, or refuse it."""
    if not isinstance(record, dict):
        return False
    if not _ENVELOPE_REQUIRED <= record.keys() <= _ENVELOPE_REQUIRED | _ENVELOPE_OPTIONAL:
        return False
    if (record["contract"] != ENVELOPE_CONTRACT or record["revision"] != ENVELOPE_REVISION
            or not all(_identifier(record[k]) for k in IDENTITY_FIELDS)
            or not _integer(record["sequence"], MAX_INTEGER)
            or record["unit"] != "1" or not _valid_clock(record["clock"])):
        return False
    if "correlation" in record and not _identifier(record["correlation"]):
        return False
    if record["status"] == "available":
        return (record["clock"]["quality"] != "lost"
                and _integer(record.get("value_ppm"), MAX_VALUE_PPM))
    return record["status"] == "unavailable" and "value_ppm" not in record


def project_clock(projection):
    """Map a clock-quality outcome to an envelope clock object, or ``None``.

    ``projection`` is a ``(quality, reference_ms, uncertainty_us)`` triple as
    produced by :mod:`engineering.integration.oaif.lifecycle`. LOST
    yields a bare ``{"quality": "lost"}`` with no timestamp or uncertainty;
    INVALID (``None`` quality) yields ``None``, and so does a triple whose
    uncertainty exceeds ``MAX_UNCERTAINTY_US`` -- a live clock reading is not
    projected into an envelope the sibling admission would refuse.
    """
    if not isinstance(projection, (list, tuple)) or len(projection) != 3:
        return None
    quality, timestamp, uncertainty = projection
    if quality == "LOST" and timestamp is None and uncertainty is None:
        return {"quality": "lost"}
    if quality not in ("SYNCHRONIZED", "HOLDOVER"):
        return None
    clock = {"quality": quality.lower(), "timestamp_ms": timestamp,
             "uncertainty_us": uncertainty}
    return clock if _valid_clock(clock) else None


def classify_freshness(record, domain, epoch, now_ms, max_age_ms) -> str:
    """Compare a usable timestamp only within its declared domain and epoch.

    Returns ``OK``, ``FUTURE``, ``STALE``, ``UNAVAILABLE`` (lost clock),
    ``INCOMPATIBLE`` (domain/epoch mismatch) or ``INVALID``. This policy does
    not infer a trusted clock from a label.

    ``INVALID`` also covers an age that cannot be distinguished from a native uint32 wrap: when
    both operands sit inside the width ``zarc/core.h`` declares and the *other* reading of the same
    bytes -- ``age + 2**32`` -- lands inside the caller's own freshness budget, ``FUTURE`` and
    ``OK`` are equally consistent with the evidence. Naming either would invent a clock ordering.
    """
    if not admit_envelope(record) or not _integer(now_ms, MAX_INTEGER) or not _integer(max_age_ms, MAX_INTEGER):
        return "INVALID"
    if (record["clock_domain"], record["epoch"]) != (domain, epoch):
        return "INCOMPATIBLE"
    clock = record["clock"]
    if clock["quality"] == "lost":
        return "UNAVAILABLE"
    age = now_ms - clock["timestamp_ms"]
    if age < 0:
        # A native `uint32_t timestamp_ms` wraps at ~49.7 days. A negative age whose wrapped
        # alternative is itself stale is an ordinary clock regression and stays FUTURE; a negative
        # age whose wrapped alternative is fresh is a modulus artefact and gets no verdict.
        if (now_ms < NATIVE_TIMESTAMP_MS_MODULUS
                and clock["timestamp_ms"] < NATIVE_TIMESTAMP_MS_MODULUS
                and age + NATIVE_TIMESTAMP_MS_MODULUS <= max_age_ms):
            return "INVALID"
        return "FUTURE"
    return "STALE" if age > max_age_ms else "OK"


@dataclass(frozen=True)
class _StreamState:
    identity: tuple
    retired: frozenset = frozenset()
    sequence: int | None = None
    timestamp: int | None = None


@dataclass
class StreamSequencing:
    """Bounded explicit stream-sequencing registry for envelope records.

    A context is registered explicitly from a record and cannot be silently
    reallocated by a received record. Duplicate registration is refused; epoch
    replacement is explicit and retains retired epochs. Rejected observations
    preserve all sequencing state. Epochs are unique within producer/stream for
    the life of this review registry; exhaustion is out of scope.
    """
    streams: dict = field(default_factory=dict)

    def _identity(self, record) -> tuple:
        return tuple(record[k] for k in IDENTITY_FIELDS) + (record["unit"],)

    def register(self, record):
        if not admit_envelope(record):
            return self, "INVALID"
        key = (record["producer"], record["stream"])
        if key in self.streams:
            return self, "REFUSED"
        return StreamSequencing({**self.streams,
                                 key: _StreamState(self._identity(record))}), "OK"

    def replace_epoch(self, record):
        if not admit_envelope(record):
            return self, "INVALID"
        key = (record["producer"], record["stream"])
        old = self.streams.get(key)
        epoch_index = IDENTITY_FIELDS.index("epoch")
        if old is None or record["epoch"] in old.retired | {old.identity[epoch_index]}:
            return self, "REFUSED"
        new = _StreamState(self._identity(record),
                           retired=old.retired | {old.identity[epoch_index]})
        return StreamSequencing({**self.streams, key: new}), "OK"

    def consume(self, record):
        if not admit_envelope(record):
            return self, "INVALID"
        key = (record["producer"], record["stream"])
        state = self.streams.get(key)
        if state is None or state.identity != self._identity(record):
            return self, "INCOMPATIBLE"
        sequence = int(record["sequence"])
        stamp = record["clock"].get("timestamp_ms")
        if ((state.sequence is not None and sequence <= state.sequence)
                or (stamp is not None and state.timestamp is not None
                    and stamp < state.timestamp)):
            return self, "OUT_OF_ORDER"
        updated = replace(state, sequence=sequence,
                          timestamp=state.timestamp if stamp is None else int(stamp))
        return StreamSequencing({**self.streams, key: updated}), "OK"


__all__ = [
    "MAX_INTEGER", "MAX_VALUE_PPM", "MAX_UNCERTAINTY_US",
    "NATIVE_TIMESTAMP_MS_MODULUS",
    "OBSERVATION_CONTRACT", "ENVELOPE_CONTRACT", "ENVELOPE_REVISION",
    "IDENTITY_FIELDS",
    "admit_observation", "admit_envelope", "project_clock",
    "classify_freshness", "StreamSequencing",
]
