"""Shared validation and hashing utilities for simulation modules."""
# SPDX-License-Identifier: Apache-2.0
import hashlib

from engineering.platform.bounded_values import require_bounded_integer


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

# `require_bounded_integer` is imported above rather than defined here: the rule and its refusal
# text are one contract shared with engineering.platform, so the simulation modules keep their
# existing import path while a second copy stays out of the tree.
