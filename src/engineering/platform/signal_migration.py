# SPDX-License-Identifier: Apache-2.0
"""Strict, read-only migration of a deliberately small DBC signal subset."""
from decimal import Decimal, localcontext
import hashlib
import re

from engineering.local_exchange.serialization import sha256_object

MAX_BYTES = 128 * 1024
MAX_SIGNALS = 128
NAME = r"[A-Za-z_][A-Za-z0-9_]{0,63}"
NUMBER = r"[+-]?(?:[0-9]{1,12}(?:\.[0-9]{1,12})?|\.[0-9]{1,12})"
FRAME = re.compile(r"BO_\s+([0-9]{1,4})\s+(" + NAME + r"):\s+([1-8])\s+(" + NAME + r")")
# DBC byte-order flag: @1 = Intel/little-endian; @0 = Motorola/big-endian
# (Vector DBC text convention). This migration subset admits only @1 signals,
# so byte_order below is always "little".
SIGNAL = re.compile(r'SG_\s+(' + NAME + r')\s*:\s*([0-9]{1,2})\|([0-9]{1,2})@1([+-])\s*'
                    r'\((' + NUMBER + r'),\s*(' + NUMBER + r')\)\s*'
                    r'\[(' + NUMBER + r')\|(' + NUMBER + r')\]\s*"([^"\\]{0,32})"\s+(' + NAME + r')')
PIN = re.compile(r"[0-9a-f]{64}")


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _pin(value):
    return isinstance(value, str) and PIN.fullmatch(value) is not None


def _raw_value(value, lo, hi):
    return type(value) is int and lo <= value <= hi


def migrate_dbc(raw, *, expected_source_sha256, allocation, expected_allocation_sha256):
    # The admitted decimal syntax and 32-bit raw range require at most 35
    # significant digits for an exact affine expression. Isolate ambient context.
    with localcontext() as context:
        context.prec = 64
        return _migrate_dbc(raw, expected_source_sha256=expected_source_sha256,
                            allocation=allocation, expected_allocation_sha256=expected_allocation_sha256)


def _migrate_dbc(raw, *, expected_source_sha256, allocation, expected_allocation_sha256):
    """Produce receive-only candidate metadata, never bus transmission code.

    Only standard-ID, little-endian, non-multiplexed integer signal records
    with one named receiver are admitted. Anything else is an explicit HOLD.
    The separate pinned allocation supplies direction, initial/invalid raw
    semantics and rights that this subset of the input does not establish.
    """
    _require(isinstance(raw, bytes) and 1 <= len(raw) <= MAX_BYTES
             and _pin(expected_source_sha256)
             and hashlib.sha256(raw).hexdigest() == expected_source_sha256,
             "source bytes or fingerprint mismatch")
    _require(isinstance(allocation, dict) and set(allocation) ==
             {"schema", "edition", "receiver", "rights", "signals"}
             and allocation["schema"] == "zarc.dbc-migration-allocation/1"
             and allocation["edition"] == "DBC-DECLARED-LE-INTEGER-SUBSET/1",
             "unsupported allocation")
    _require(_pin(expected_allocation_sha256)
             and sha256_object(allocation) == expected_allocation_sha256,
             "allocation fingerprint mismatch")
    receiver = allocation["receiver"]
    rights = allocation["rights"]
    _require(isinstance(receiver, str) and re.fullmatch(NAME, receiver) is not None,
             "invalid receiver")
    _require(isinstance(rights, dict) and set(rights) == {"basis", "review_sha256"}
             and rights["basis"] in ("SYNTHETIC", "LICENSED_DECLARATION")
             and _pin(rights["review_sha256"]), "rights declaration required")
    policies = allocation["signals"]
    _require(isinstance(policies, dict) and 1 <= len(policies) <= MAX_SIGNALS
             and all(isinstance(k, str) and len(k) <= 129 for k in policies),
             "invalid signal allocation")
    try:
        lines = raw.decode("ascii").splitlines()
    except UnicodeError as exc:
        raise ValueError("unsupported source encoding") from exc
    losses, frames, signals, ranges = [], {}, {}, {}
    current = None
    version = None
    def loss(line, reason):
        losses.append({"line": line, "reason": reason})
    for number, line in enumerate(lines, 1):
        line = line.strip()
        if not line:
            continue
        if len(line) > 1024:
            loss(number, "line outside supported bound")
            continue
        match = re.fullmatch(r'VERSION "([^"\\]{1,64})"', line)
        if match:
            if version is not None:
                loss(number, "duplicate source version")
            else:
                version = match[1]
            continue
        match = FRAME.fullmatch(line)
        if match:
            frame_id, name, size, sender = match.groups()
            frame_id, size = int(frame_id), int(size)
            if frame_id > 2047 or frame_id in frames or any(f["name"] == name for f in frames.values()):
                current = None
                loss(number, "unsupported or duplicate frame identity")
                continue
            frames[frame_id] = {"name": name, "length_bytes": size, "sender": sender}
            ranges[frame_id] = set()
            current = frame_id
            continue
        match = SIGNAL.fullmatch(line)
        if match and current is not None:
            name, start, width, sign, factor, offset, minimum, maximum, unit, recipient = match.groups()
            start, width = int(start), int(width)
            frame = frames[current]
            key = frame["name"] + "." + name
            if (key in signals or len(signals) >= MAX_SIGNALS or not 1 <= width <= 32
                    or start + width > frame["length_bytes"] * 8 or recipient != receiver
                    or frame["sender"] == receiver):
                loss(number, "unsupported signal identity, layout or direction")
                continue
            bits = set(range(start, start + width))
            if bits & ranges[current]:
                loss(number, "overlapping signal layout")
                continue
            ranges[current].update(bits)
            factor, offset, minimum, maximum = map(Decimal, (factor, offset, minimum, maximum))
            lo, hi = (-(1 << (width - 1)), (1 << (width - 1)) - 1) if sign == "-" else (0, (1 << width) - 1)
            endpoints = (Decimal(lo) * factor + offset, Decimal(hi) * factor + offset)
            if factor == 0 or not min(endpoints) <= minimum <= maximum <= max(endpoints):
                loss(number, "declared range outside representable scaled interval")
                continue
            policy = policies.get(key)
            if (not isinstance(policy, dict) or set(policy) != {"native_id", "initial_raw", "invalid_raw"}
                    or not isinstance(policy["native_id"], str)
                    or re.fullmatch(NAME, policy["native_id"]) is None
                    or not _raw_value(policy["initial_raw"], lo, hi)
                    or not _raw_value(policy["invalid_raw"], lo, hi)
                    or policy["initial_raw"] == policy["invalid_raw"]
                    or not minimum <= Decimal(policy["initial_raw"]) * factor + offset <= maximum):
                loss(number, "missing or invalid native initial/invalid allocation")
                continue
            signals[key] = {"source_id": key, "native_id": policy["native_id"], "frame_id": current,
                            "frame_length_bytes": frame["length_bytes"], "sender": frame["sender"],
                            "receiver": receiver, "direction": "receive", "start_bit": start,
                            "width_bits": width, "signed": sign == "-", "byte_order": "little",
                            "factor_decimal": format(factor, "f"), "offset_decimal": format(offset, "f"),
                            "minimum_decimal": format(minimum, "f"), "maximum_decimal": format(maximum, "f"),
                            "unit": unit, "initial_raw": policy["initial_raw"], "invalid_raw": policy["invalid_raw"]}
            continue
        if line.startswith("BO_"):
            current = None
        loss(number, "unsupported source construct")
    if version is None:
        loss(None, "missing source version")
    if set(signals) != set(policies):
        loss(None, "source and allocated signal inventory differ")
    if len({s["native_id"] for s in signals.values()}) != len(signals):
        loss(None, "ambiguous native signal identity")
    if set(frames) != {s["frame_id"] for s in signals.values()}:
        loss(None, "frame without admitted signal")
    candidate = None if losses else {"schema": "zarc.receive-signal-configuration/1",
                                     "source_version": version, "signals": [signals[k] for k in sorted(signals)]}
    result = {"schema": "zarc.dbc-migration-review/1", "source_sha256": expected_source_sha256,
              "allocation_sha256": expected_allocation_sha256, "rights": dict(rights),
              "source_version": version, "losses": losses, "candidate_configuration": candidate,
              "candidate_configuration_sha256": None if candidate is None else sha256_object(candidate),
              "translation_result": "HOLD" if losses else "CANDIDATE",
              "native_build": "NOT RUN", "rights_authentication": "NOT RUN",
              "control_authority": False, "acceptance": "NOT RUN"}
    return {**result, "report_sha256": sha256_object(result)}
