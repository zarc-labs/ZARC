"""Shared validation and hashing utilities for simulation modules."""
# SPDX-License-Identifier: Apache-2.0
import hashlib


def require(condition, message):
    if not condition:
        raise ValueError(message)


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def exact(record, fields):
    require(type(record) is dict and set(record) == set(fields),
            "unknown or missing topology fields")


DATA_URI_PREFIX = "data:application/octet-stream;base64,"


def require_bounded_integer(value, low, high, message="invalid bounded integer"):
    """One rule for a bounded integer: exact int type inside [low, high], else ValueError.

    ``type(value) is not int`` is deliberate so a bool never passes as a number.
    The refused value and the range are stated so the message identifies the field
    without the caller having to reconstruct them.
    """
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{message}: expected an integer in {low}..{high}, "
                         f"got {repr(value)[:40]}")
    return value
