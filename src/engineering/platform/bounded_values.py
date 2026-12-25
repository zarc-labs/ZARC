"""The canonical bounded-integer refusal rule for platform record contracts.

One implementation, deliberately: the text it raises is part of the observable contract of the
records that call it, so the packages that share it must not each keep their own copy.
:mod:`engineering.simulation._utilities` re-exports it, which is how the sixteen simulation
modules that validate bounded fields keep importing it from the same place (row Z1-001 moved it
here so the platform conversion and memory-summary contracts can use it without the
`platform` -> `simulation` edge the package census records as debt).
"""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations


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
