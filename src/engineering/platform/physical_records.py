# SPDX-License-Identifier: Apache-2.0
"""Shared validation and canonical row encoding for physical campaign records."""
import json
import re


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def integer(value, minimum=0):
    return type(value) is int and minimum <= value <= 2**63 - 1


def digest(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def identity(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value) is not None


def exact(rows, fields):
    require(isinstance(rows, dict) and set(rows) == set(fields), "allocation mismatch")


def canonical_row(row):
    return json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii") + b"\n"
