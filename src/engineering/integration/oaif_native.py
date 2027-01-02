# SPDX-License-Identifier: Apache-2.0
"""Native OAIF value operations for ZARC, not document admission.

Declarations supplied to these operations must have been admitted separately.
No physical transformation or timing semantics are inferred.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from importlib.resources import files
import json
import re
from typing import Any, Mapping


@dataclass(frozen=True)
class ReleasePin:
    repository: str
    version: str
    commit: str
    tree: str

    @property
    def tag(self) -> str:
        return f"v{self.version}"


OAIF_RELEASE = ReleasePin(
    repository="zarc-labs/OAIF",
    # Independent upstream VERSION bytes from the frozen OAIF commit below.
    version=files("engineering.integration").joinpath("oaif7-version.txt").read_text(encoding="utf-8").strip(),
    commit="1afe750752a7501aa4808703b4e66c90703f5c52",
    tree="07983564aec0d049e909a1e5623234d87ad20be1",
)


class ContractValueError(ValueError):
    """Refused value operation, not a declaration admission result."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _refuse(code: str, message: str) -> None:
    raise ContractValueError(code, message)


def _scalar_string(value: Any, code: str) -> str:
    if not isinstance(value, str) or any(
        0xD800 <= ord(character) <= 0xDFFF for character in value
    ):
        _refuse(code, "Expected a Unicode scalar string")
    return value


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            _refuse("PARSE_REFUSE", "Duplicate JSON object member")
        result[key] = value
    return result


def _nonfinite(token: str) -> None:
    _refuse("PARSE_REFUSE", "Non-finite JSON number")


def _unicode_walk(value: Any) -> None:
    if isinstance(value, str):
        _scalar_string(value, "PARSE_REFUSE")
    elif isinstance(value, dict):
        for key, child in value.items():
            _scalar_string(key, "PARSE_REFUSE")
            _unicode_walk(child)
    elif isinstance(value, list):
        for child in value:
            _unicode_walk(child)


def decode_document(data: bytes | str) -> dict[str, Any]:
    """Decode an OAIF JSON object (EN-R01/02), without schema admission.

    Fractional and exponent tokens remain Decimal, even if integral.
    Integer-token values remain int. Host number and nesting limits apply.
    """
    try:
        if isinstance(data, bytes):
            data = data.decode("utf-8")
        elif not isinstance(data, str):
            _refuse("PARSE_REFUSE", "Expected bytes or text")
        result = json.loads(
            data, object_pairs_hook=_pairs, parse_float=Decimal,
            parse_constant=_nonfinite,
        )
        if not isinstance(result, dict):
            _refuse("PARSE_REFUSE", "OAIF document must be an object")
        _unicode_walk(result)
        return result
    except ContractValueError:
        raise
    except (ValueError, ArithmeticError, RecursionError) as error:
        raise ContractValueError("PARSE_REFUSE", str(error)) from error


def _canonical_domain(value: Any) -> None:
    kind = type(value)
    if kind is str:
        _scalar_string(value, "EP_CANONICAL_DOMAIN")
    elif value is None or kind is bool:
        return
    elif kind is int and -(2**53 - 1) <= value <= 2**53 - 1:
        return
    elif kind is list:
        for item in value:
            _canonical_domain(item)
    elif kind is dict:
        for key, item in value.items():
            _scalar_string(key, "EP_CANONICAL_DOMAIN")
            _canonical_domain(item)
    else:
        _refuse("EP_CANONICAL_DOMAIN", "Value outside canonical artifact domain")


def canonical_artifact_bytes(value: Any) -> bytes:
    """EP-R09 restricted artifact serialization, not generic canonical JSON."""
    try:
        _canonical_domain(value)
        return json.dumps(
            value, ensure_ascii=True, sort_keys=True,
            separators=(",", ":"), allow_nan=False,
        ).encode("ascii")
    except RecursionError as error:
        raise ContractValueError("EP_CANONICAL_DOMAIN", "Too deeply nested") from error


def _integer(value: Any, low: int, high: int, code: str) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"0|-?[1-9][0-9]*", value):
        _refuse(code, "Expected canonical decimal integer string")
    if len(value) > 20:
        _refuse(code, "Integer outside declared bounds")
    result = int(value)
    if not low <= result <= high:
        _refuse(code, "Integer outside declared bounds")
    return result


def _storage(primitive: str) -> tuple[int, int]:
    if not isinstance(primitive, str):
        _refuse("VALUE_TYPE", "Unknown integer primitive")
    match = re.fullmatch(r"(int|uint)(8|16|32|64)", primitive)
    if match is None:
        _refuse("VALUE_TYPE", "Unknown integer primitive")
    bits = int(match.group(2))
    if match.group(1) == "uint":
        return 0, (1 << bits) - 1
    return -(1 << (bits - 1)), (1 << (bits - 1)) - 1


def integer_value(value: Any, primitive: str) -> int:
    """Interpret one canonical integer or duration (VD-R02/07)."""
    return _integer(value, *_storage("int64" if primitive == "duration" else primitive),
                    "VALUE_INTEGER")


def _ratio(value: Any, low: int, high: int, code: str) -> Fraction:
    if not isinstance(value, dict) or set(value) != {"numerator", "denominator"}:
        _refuse(code, "Expected numerator and denominator")
    numerator = _integer(value["numerator"], low, high, code)
    denominator = _integer(value["denominator"], 1, (1 << 64) - 1, code)
    result = Fraction(numerator, denominator)
    if (result.numerator, result.denominator) != (numerator, denominator):
        _refuse(code, "Rational must be in lowest terms")
    return result


def rational_value(value: Any) -> Fraction:
    """Interpret an exact signed rational (VD-R08)."""
    return _ratio(value, -(1 << 63), (1 << 63) - 1, "VALUE_RATIONAL")


def float_bits(value: Any, primitive: str) -> int:
    """Return finite IEEE bits (VD-R03), preserving signed zero."""
    fields = {"float16": (4, 5, 10), "float32": (8, 8, 23), "float64": (16, 11, 52)}
    if not isinstance(primitive, str) or primitive not in fields:
        _refuse("VALUE_TYPE", "Unknown floating-point primitive")
    digits, exponent, fraction = fields[primitive]
    if not isinstance(value, str) or not re.fullmatch(f"[0-9a-f]{{{digits}}}", value):
        _refuse("VALUE_FLOAT", "Expected exact lowercase hexadecimal bits")
    result = int(value, 16)
    if (result >> fraction) & ((1 << exponent) - 1) == (1 << exponent) - 1:
        _refuse("VALUE_FLOAT", "Non-finite bit pattern")
    return result



def _affine(declaration: Mapping[str, Any]) -> tuple[Fraction, Fraction]:
    if not isinstance(declaration, Mapping):
        _refuse("VALUE_TYPE", "Expected an admitted declaration")
    scale = _ratio(declaration.get("scale"), 1, (1 << 64) - 1, "VALUE_RATIONAL")
    offset = rational_value(declaration.get("offset"))
    return scale, offset


def fixed_value(raw: Any, declaration: Mapping[str, Any]) -> Fraction:
    """Interpret raw fixed-point storage using the declared exact affine map."""
    if not isinstance(declaration, Mapping) or declaration.get("kind") != "fixed":
        _refuse("VALUE_TYPE", "Expected an admitted fixed declaration")
    scale, offset = _affine(declaration)
    return _integer(raw, *_storage(declaration.get("storage")), "VALUE_INTEGER") * scale + offset


def _exact(value: Any) -> Fraction:
    if type(value) is int or isinstance(value, Fraction):
        return Fraction(value)
    _refuse("VALUE_TYPE", "Supply an exact integer or Fraction, not a host float")


def fixed_raw(value: Fraction, declaration: Mapping[str, Any]) -> str:
    """Apply inverse fixed conversion and declared rounding (SL-R09)."""
    if not isinstance(declaration, Mapping) or declaration.get("kind") != "fixed":
        _refuse("VALUE_TYPE", "Expected an admitted fixed declaration")
    scale, offset = _affine(declaration)
    raw = (_exact(value) - offset) / scale
    rounding = declaration.get("rounding")
    if rounding == "reject":
        if raw.denominator != 1:
            _refuse("VALUE_FRACTION", "Nonintegral fixed storage")
        result = raw.numerator
    elif rounding == "floor":
        result = raw.numerator // raw.denominator
    elif rounding == "nearest-even":
        result = round(raw)
    else:
        _refuse("VALUE_TYPE", "Unknown fixed rounding mode")
    low, high = _storage(declaration.get("storage"))
    if not low <= result <= high:
        _refuse("VALUE_OVERFLOW", "Fixed storage outside declared bounds")
    return str(result)


def reencode_fixed(raw: Any, source: Mapping[str, Any], target: Mapping[str, Any]) -> str:
    """Re-express raw fixed storage using exact arithmetic (SL-R09).

    The caller supplies admitted declarations for the same numerical quantity
    and frame. No unit or frame conversion is inferred. Only the target
    declaration's rounding is applied, once, at its storage boundary.
    """
    return fixed_raw(fixed_value(raw, source), target)


def _resolve(library: Mapping[str, Any], table: str, key: str) -> Mapping[str, Any]:
    if not isinstance(library, Mapping) or not isinstance(key, str):
        _refuse("VALUE_TYPE", "Expected a library and exact local identifier")
    declarations = library.get(table)
    if not isinstance(declarations, list):
        _refuse("VALUE_TYPE", f"Missing declaration table: {table}")
    matches = [
        item for item in declarations
        if isinstance(item, dict) and item.get("id") == key
    ]
    if len(matches) != 1:
        _refuse("VALUE_TYPE", f"Unresolved or ambiguous local identifier: {table}/{key}")
    return matches[0]


def _quantity_units(
    library: Mapping[str, Any],
    quantity: str,
    source_unit: str,
    target_unit: str,
    source_frame: str | None,
    target_frame: str | None,
) -> tuple[Fraction, Fraction, Fraction, Fraction]:
    declared = _resolve(library, "quantities", quantity)
    source = _resolve(library, "units", source_unit)
    target = _resolve(library, "units", target_unit)
    canonical = _resolve(library, "units", declared.get("unit"))
    dimension = declared.get("dimension")
    if any(unit.get("dimension") != dimension for unit in (source, target, canonical)):
        _refuse("VALUE_DIMENSION", "Unit dimension differs from quantity")
    if _affine(canonical) != (Fraction(1), Fraction(0)):
        _refuse("SEM_CANONICAL_UNIT", "Canonical unit must be normalized")
    if source_frame != target_frame:
        _refuse("VALUE_DIMENSION", "Frame transformation is not inferred")
    if source_frame is not None:
        _resolve(library, "frames", source_frame)
    scale_source, offset_source = _affine(source)
    scale_target, offset_target = _affine(target)
    return scale_source, offset_source, scale_target, offset_target


def convert_quantity(
    value: Fraction,
    library: Mapping[str, Any],
    quantity: str,
    source_unit: str,
    target_unit: str,
    *,
    source_frame: str | None = None,
    target_frame: str | None = None,
) -> Fraction:
    """Convert within one identified quantity and one frame (SL-R04/09).

    The caller supplies one admitted local library; dimension equality alone
    never selects a quantity and this API performs no frame transformation.
    """
    ss, so, ts, to = _quantity_units(
        library, quantity, source_unit, target_unit, source_frame, target_frame)
    return (_exact(value) * ss + so - to) / ts


def convert_measurement(
    value: Any,
    absolute_uncertainty: Any,
    library: Mapping[str, Any],
    quantity: str,
    source_unit: str,
    target_unit: str,
    *,
    source_frame: str | None = None,
    target_frame: str | None = None,
) -> dict[str, dict[str, str]]:
    """Convert declared exact measurement value and absolute uncertainty.

    Inputs are reduced signed and unsigned 64-bit rational objects respectively.
    Unit offsets apply only to the value; uncertainty scales by the positive
    ratio of unit scales. Results are unbounded exact rational objects for
    offline computation, not necessarily admissible wire measurements.
    No frame transformation, calibration or missing observation is inferred.
    """
    ss, so, ts, to = _quantity_units(
        library, quantity, source_unit, target_unit, source_frame, target_frame)
    measurement = rational_value(value)
    uncertainty = _ratio(absolute_uncertainty, 0, (1 << 64) - 1, "VALUE_RATIONAL")
    return {
        "value": _ratio_object((measurement * ss + so - to) / ts),
        "absoluteUncertainty": _ratio_object(uncertainty * ss / ts),
    }


def convert_measurement_wire(
    value: Any,
    absolute_uncertainty: Any,
    library: Mapping[str, Any],
    quantity: str,
    source_unit: str,
    target_unit: str,
    *,
    source_frame: str | None = None,
    target_frame: str | None = None,
) -> dict[str, dict[str, str]]:
    """Convert exactly and require both result fields to fit OAIF rational bounds.

    Unlike the unbounded computational result, this pair fits the signed value
    and unsigned absolute-uncertainty wire fields. No rounding or saturation
    is applied. This is not admission of a complete measurement document.
    """
    result = convert_measurement(
        value, absolute_uncertainty, library, quantity, source_unit, target_unit,
        source_frame=source_frame, target_frame=target_frame)
    try:
        rational_value(result["value"])
        _ratio(result["absoluteUncertainty"], 0, (1 << 64) - 1, "VALUE_RATIONAL")
    except ContractValueError as error:
        if error.code != "VALUE_RATIONAL":
            raise
        raise ContractValueError("VALUE_OVERFLOW",
                                 "Exact measurement result exceeds wire rational bounds") from error
    return result


def bounded_text(value: Any, max_utf8_bytes: int) -> str:
    """Interpret a bounded text value (SL-R08, VD-R06)."""
    text = _scalar_string(value, "VALUE_TYPE")
    if type(max_utf8_bytes) is not int or max_utf8_bytes < 1:
        _refuse("VALUE_TYPE", "Invalid declared bound")
    if len(text.encode("utf-8")) > max_utf8_bytes:
        _refuse("VALUE_LENGTH", "UTF-8 byte limit exceeded")
    return text


def bounded_bytes(value: Any, max_bytes: int) -> bytes:
    """Interpret bounded octets, preserving distinction from other JSON tokens."""
    if not isinstance(value, list) or any(
        type(item) is not int or not 0 <= item <= 255 for item in value
    ):
        _refuse("VALUE_TYPE", "Expected a JSON array of octets")
    if type(max_bytes) is not int or max_bytes < 1:
        _refuse("VALUE_TYPE", "Invalid declared bound")
    if len(value) > max_bytes:
        _refuse("VALUE_LENGTH", "Octet limit exceeded")
    return bytes(value)


def _ratio_object(value: Fraction) -> dict[str, str]:
    return {"numerator": str(value.numerator), "denominator": str(value.denominator)}


def evaluate_semantic_value_case(
    library: Mapping[str, Any], test_case: Mapping[str, Any]
) -> dict[str, str] | str:
    """Adapt portable semantic-library exact-value case inputs.

    This adapter invokes native operations without consulting expected results.
    It does not execute declaration mutations or establish conformance.
    """
    try:
        kind = test_case.get("kind")
        if kind == "unit":
            return _ratio_object(convert_quantity(
                rational_value(test_case["input"]), library, test_case["quantity"],
                test_case["from"], test_case["to"],
            ))
        if kind in ("fixed-decode", "fixed-encode", "boundedText", "boundedBytes"):
            declaration = _resolve(library, "types", test_case["type"])
            if kind == "fixed-decode":
                return _ratio_object(fixed_value(test_case["raw"], declaration))
            if kind == "fixed-encode":
                adjusted = dict(declaration)
                if "rounding" in test_case:
                    adjusted["rounding"] = test_case["rounding"]
                return fixed_raw(rational_value(test_case["input"]), adjusted)
            if declaration.get("kind") != kind:
                _refuse("VALUE_TYPE", "Case type does not match declaration")
            if kind == "boundedText":
                bounded_text(test_case["input"], test_case.get(
                    "maxUtf8Bytes", declaration.get("maxUtf8Bytes"),
                ))
            else:
                bounded_bytes(test_case["octets"], test_case.get(
                    "maxBytes", declaration.get("maxBytes"),
                ))
            return "ADMIT"
        return "UNSUPPORTED_CASE"
    except ContractValueError as error:
        return error.code


def encoding_outcome(data: bytes | str) -> str:
    """Portable parsing-only verdict, separate from semantic admission."""
    try:
        decode_document(data)
        return "PARSE_ADMIT"
    except ContractValueError:
        return "PARSE_REFUSE"
