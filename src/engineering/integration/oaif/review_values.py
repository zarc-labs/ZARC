# SPDX-License-Identifier: Apache-2.0
"""Evaluate one portable review value against the contract member it names.

The OAIF 5.0.0 profile devotes `specification/review-values.md` to this question and the pinned
release ships a semantic case pair (``R11``) whose published verdicts are decided here and nowhere
else in this package. Before this module, the only thing in ZARC that could tell a float32 bit
pattern from a stray word was a rule written inside the acceptance suite, which is the arrangement
`docs/governance/wp13-paired-matrix-2026-12-28.json` row f recorded as a gap: the product
structurally *admits* ``{"value": "xyz"}``, because `schemas/value.schema.json` types `value` as
"object | array | string | boolean | null" and never looks inside the string, and the structural
leg is therefore not where the published refusal lives.

Every rule below is read from the pinned table, not invented here:

* the encoding per semantic type -- `specification/review-values.md` review-representation table;
* "specified binary floating-point representation, finite values only by default" --
  `specification/core.md` primitive table;
* the exact-quantity discipline (quoted strings, no JSON number for a quantity) --
  `specification/core.md` and the value schema's own description;
* a member applying both its referenced type and its direct range, and a selection naming an
  operation or action being refused -- `specification/review-values.md` first paragraph.

Floating bit patterns are decoded to `fractions.Fraction`, because the profile states the
interpretation is mathematical -- "float32 41a00000 is 20" -- precisely so host rounding cannot
decide a range check.

Scope is declared rather than implied. The table's named-type rows (`record`, `enum`, `union`,
`array`/`sequence`, `map`, `nullable`, `tensor`, `scalar alias`) are reported as
``REVIEW_VALUE_NOT_EVALUATED`` with the kind that stopped it. That is the honest answer, and it is
the same answer the profile gives for opaque tensor element data; a checker that returned a clean
result for a structure it never inspected would be the fake implementation this mandate rules out.
"""
from __future__ import annotations

import re
from fractions import Fraction
from typing import Any, Mapping, Sequence

from engineering.integration.oaif.model import (INT_WIDTH_RX, ModelError, PRIMITIVES, exact_value)

#: Hex widths and IEEE-style layouts, keyed by the primitive token `model.PRIMITIVES` enumerates.
#: (sign bits, exponent bits, significand bits) for the formats named in the pinned primitive table.
FLOAT_LAYOUTS = {"float16": (1, 5, 10), "bfloat16": (1, 8, 7), "float32": (1, 8, 23),
                 "float64": (1, 11, 52)}
#: The value-document keys the profile closes: format, value, and exactly one of type or member.
SELECTION_KEYS = ("type", "member")
MAX_REVIEW_NUMERIC_CHARS = 80
HEX_RX = re.compile(r"[0-9a-f]+\Z")


class ReviewValueError(ValueError):
    """The review value cannot be graded at all: a malformed selection or an unreadable contract."""


def _selection(document: Mapping[str, Any]) -> tuple[str, str]:
    keys = [key for key in SELECTION_KEYS if document.get(key) is not None]
    if len(keys) != 1:
        raise ReviewValueError(f"a review value selects exactly one of {', '.join(SELECTION_KEYS)}; "
                               f"this document names {len(keys)}")
    return keys[0], str(document[keys[0]])


def _member(contract: Mapping[str, Any], name: str) -> dict[str, Any]:
    members = contract.get("members") or {}
    entry = members.get(name)
    if not isinstance(entry, Mapping):
        raise ReviewValueError(f"{contract.get('id')}: the contract declares no member {name!r}")
    return dict(entry)


def decode_float(text: str, kind: str) -> Fraction:
    """An IEEE-style bit pattern as an exact rational, refusing nonfinite and negative zero.

    The lexical law is the profile's own: lowercase, fixed width for the named format, no sign and
    no prefix. The rejection of nonfinite and negative-zero patterns is the exceptional-value policy
    in the same table row; this function does not decide which values a *contract* permits.
    """
    sign, exponent_bits, significand_bits = FLOAT_LAYOUTS[kind]
    width = sign + exponent_bits + significand_bits
    if len(text) != width // 4 or not HEX_RX.fullmatch(text):
        raise ReviewValueError(f"{kind}: expected {width // 4} lowercase hex characters, got {text!r}")
    bits = int(text, 16)
    mantissa_mask = (1 << significand_bits) - 1
    exponent_mask = (1 << exponent_bits) - 1
    sign_bit = bits >> (width - 1)
    exponent = (bits >> significand_bits) & exponent_mask
    fraction = bits & mantissa_mask
    if exponent == exponent_mask:
        raise ReviewValueError(f"{kind}: nonfinite bit pattern {text!r} is not an admitted value")
    if sign_bit and exponent == 0 and fraction == 0:
        raise ReviewValueError(f"{kind}: negative zero {text!r} is rejected by the profile")
    bias = (1 << (exponent_bits - 1)) - 1
    if exponent == 0:
        # Subnormal: no implicit leading one, and the exponent is pinned at the minimum.
        value = Fraction(fraction, 1 << (bias - 1 + significand_bits))
    else:
        mantissa = fraction | (1 << significand_bits)
        value = Fraction(mantissa, 1 << significand_bits) * Fraction(2) ** (exponent - bias)
    return -value if sign_bit else value


def _lexical(text: Any, kind: str, findings: list[str], path: str) -> bool:
    if not isinstance(text, str):
        findings.append(f"{path}: a review {kind} must be a quoted string, not a JSON {type(text).__name__}")
        return False
    if len(text) > MAX_REVIEW_NUMERIC_CHARS:
        findings.append(f"{path}: review numeric exceeds {MAX_REVIEW_NUMERIC_CHARS} characters")
        return False
    return True


def review_value_findings(contract: Mapping[str, Any], document: Mapping[str, Any]) -> list[str]:
    """Refusals for one review value against one contract.

    Empty means nothing was refused, which includes a value this build does not evaluate; callers
    that need the distinction read ``review_value_review`` and its status rather than this list.
    """
    return review_value_review(contract, document)["findings"]


def review_value_review(contract: Mapping[str, Any], document: Mapping[str, Any]) -> dict[str, Any]:
    """Grade a review value, or say which part of the profile this build does not evaluate."""
    kind, selected = _selection(document)
    out: dict[str, Any] = {"schema": "zarc.oaif6-review-value/1", "selection": kind,
                           "selected": selected, "findings": [], "primitive": None,
                           "status": "REVIEW_VALUE_CONSISTENT", "conformance_claim": "NONE",
                           "authorization_claim": "NONE"}
    if kind == "member":
        entry = _member(contract, selected)
        if entry.get("kind") not in ("property", "stream", "event"):
            raise ReviewValueError(f"members.{selected}: a review value selects a property, event or "
                                   f"stream, not kind {entry.get('kind')!r}")
        out["member_kind"] = entry.get("kind")
        primitive, range_endpoints = entry.get("type"), entry.get("range")
    else:
        primitive, range_endpoints = selected, None
    if primitive not in PRIMITIVES:
        declared = (contract.get("types") or {}).get(str(primitive)) or {}
        out["status"] = "REVIEW_VALUE_NOT_EVALUATED"
        out["declared_kind"] = declared.get("kind", "unknown")
        out["findings"] = []
        out["reason"] = (f"{primitive} is not a primitive of the pinned table; the named-type rows of "
                         f"specification/review-values.md are not evaluated by this build")
        return out
    out["primitive"] = primitive
    text = document.get("value")
    findings: list[str] = out["findings"]
    path = f"$[{selected}]"
    if primitive == "bool":
        if not isinstance(text, bool):
            findings.append(f"{path}: bool is a JSON boolean in the review representation")
        return _finish(out, findings, None)
    if primitive == "unit":
        if text is not None:
            findings.append(f"{path}: unit's sole value is an explicit null")
        return _finish(out, findings, None)
    if not _lexical(text, "quantity", findings, path):
        return _finish(out, findings, None)
    value: Fraction | None = None
    if primitive in FLOAT_LAYOUTS:
        try:
            value = decode_float(text, primitive)
        except ReviewValueError as exc:
            findings.append(f"{path}: {exc}")
    elif INT_WIDTH_RX.fullmatch(primitive):
        if not re.fullmatch(r"-?(0|[1-9][0-9]*)\Z", text):
            findings.append(f"{path}: {primitive} is a canonical decimal integer string")
        else:
            value = Fraction(int(text))
            width = INT_WIDTH_RX.fullmatch(primitive)
            bits = int(width[2])
            floor, ceiling = (0, (1 << bits) - 1) if width[1] else (-(1 << (bits - 1)), (1 << (bits - 1)) - 1)
            if not floor <= value <= ceiling:
                findings.append(f"{path}: {text} is outside the {primitive} domain")
    elif primitive == "decimal" or primitive == "rational":
        try:
            value = exact_value(text, path)
        except ModelError as exc:
            findings.append(f"{path}: {exc}")
    if value is None:
        return _finish(out, findings, None)
    if range_endpoints:
        low, high = _range(contract, selected, range_endpoints, primitive)
        if not low <= value <= high:
            findings.append(f"{path}: {text} is outside the declared range "
                            f"[{range_endpoints[0]}, {range_endpoints[1]}]")
    return _finish(out, findings, value)


def _range(contract: Mapping[str, Any], selected: str, endpoints: Sequence[Any],
           primitive: str) -> tuple[Fraction, Fraction]:
    try:
        low, high = (exact_value(str(text), f"members.{selected}.range") for text in endpoints)
    except ModelError as exc:
        raise ReviewValueError(f"{contract.get('id')}: the member range is unreadable: {exc}") from exc
    if low > high:
        raise ReviewValueError(f"members.{selected}.range: endpoints reversed")
    return low, high


def _finish(out: dict[str, Any], findings: list[str], value: Fraction | None) -> dict[str, Any]:
    out["findings"] = findings
    out["status"] = "REVIEW_VALUE_CONSISTENT" if not findings else "REVIEW_VALUE_REFUSED"
    out["exact_value"] = None if value is None else str(value)
    return out


__all__ = ["FLOAT_LAYOUTS", "MAX_REVIEW_NUMERIC_CHARS", "ReviewValueError", "decode_float",
           "review_value_findings", "review_value_review"]
