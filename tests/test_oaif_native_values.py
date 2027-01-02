# SPDX-License-Identifier: Apache-2.0
"""Focused native OAIF value operations; not full OAIF conformance."""
from decimal import Decimal
from fractions import Fraction
from importlib.resources import files
import unittest

from engineering.integration import oaif_native as native


def ratio(numerator, denominator=1):
    return {"numerator": str(numerator), "denominator": str(denominator)}


def unit(identifier, dimension, scale=1, offset=0):
    return {
        "id": identifier,
        "dimension": dimension,
        "scale": ratio(Fraction(scale).numerator, Fraction(scale).denominator),
        "offset": ratio(Fraction(offset).numerator, Fraction(offset).denominator),
    }


TEMPERATURE = [0, 0, 0, 0, 1, 0, 0]
SPEED = [1, 0, -1, 0, 0, 0, 0]
FIXED = {
    "id": "sampleFixed",
    "kind": "fixed",
    "storage": "int16",
    "scale": ratio(1, 10),
    "offset": ratio(-1, 2),
    "rounding": "nearest-even",
}


def library():
    return {
        "units": [
            unit("kelvin", TEMPERATURE),
            unit("celsius", TEMPERATURE, offset=Fraction(5463, 20)),
            unit("metresPerSecond", SPEED),
            unit("kilometresPerHour", SPEED, scale=Fraction(5, 18)),
        ],
        "quantities": [
            {"id": "speed", "unit": "metresPerSecond", "dimension": SPEED},
            {"id": "temperature", "unit": "kelvin", "dimension": TEMPERATURE},
        ],
        "types": [dict(FIXED), {"id": "label", "kind": "boundedText", "maxUtf8Bytes": 3},
                  {"id": "octets", "kind": "boundedBytes", "maxBytes": 3}],
        "frames": [{"id": "reference"}, {"id": "another"}],
    }


class NativeValueTests(unittest.TestCase):
    def assert_refusal(self, code, function, *args, **kwargs):
        with self.assertRaises(native.ContractValueError) as error:
            function(*args, **kwargs)
        self.assertEqual(error.exception.code, code)

    def test_frozen_oaif_version_resource_is_independent_of_product_version(self):
        resource = files("engineering.integration").joinpath("oaif7-version.txt")
        self.assertEqual(resource.read_bytes(), b"7.0.0\n")
        self.assertEqual(native.OAIF_RELEASE.version, resource.read_text(encoding="utf-8").strip())
        self.assertEqual(native.OAIF_RELEASE.tag, "v7.0.0")

    def test_integer_and_rational_domains(self):
        self.assertEqual(native.integer_value("18446744073709551615", "uint64"), 2**64 - 1)
        self.assertEqual(native.integer_value("-9223372036854775808", "duration"), -(2**63))
        for bad in ("-0", "01", "+1", "1\n", "18446744073709551616", 1, True):
            with self.subTest(bad=bad):
                self.assert_refusal("VALUE_INTEGER", native.integer_value, bad, "uint64")
        self.assertEqual(native.rational_value(ratio(-1, 3)), Fraction(-1, 3))
        for bad in (ratio(2, 4), ratio(0, 2), ratio(1, 0), ratio(2**63, 1)):
            self.assert_refusal("VALUE_RATIONAL", native.rational_value, bad)

    def test_float_bits_distinguish_zeros_and_refuse_nonfinite(self):
        for primitive, positive, negative, nonfinite in (
            ("float16", "0000", "8000", "7c00"),
            ("float32", "00000000", "80000000", "7fc00000"),
            ("float64", "0000000000000000", "8000000000000000", "7ff0000000000000"),
        ):
            with self.subTest(primitive=primitive):
                self.assertEqual(native.float_bits(positive, primitive), 0)
                self.assertNotEqual(native.float_bits(negative, primitive), 0)
                self.assert_refusal("VALUE_FLOAT", native.float_bits, nonfinite, primitive)

    def test_encoding_fraction_tokens_and_refusal(self):
        result = native.decode_document(b'{"integer":1,"decimal":1.0,"exponent":1e0}')
        self.assertIs(type(result["integer"]), int)
        self.assertIs(type(result["decimal"]), Decimal)
        self.assertIs(type(result["exponent"]), Decimal)
        for input_text in (b'{"x":1,"x":2}', b'{"x":"\\ud800"}', b'{"x":NaN}',
                           b'\xef\xbb\xbf{}', b'{}[]', b'[]', b'{"x":"\xff"}'):
            with self.subTest(input_text=input_text):
                self.assert_refusal("PARSE_REFUSE", native.decode_document, input_text)

    def test_artifact_canonical_bytes(self):
        # U+E000 sorts before U+1F600 by scalar sequence rather than UTF-16 order.
        result = native.canonical_artifact_bytes(
            {"\U0001f600": "é", "a": [0, True, None, "/"], "\ue000": "\x7f"}
        )
        self.assertEqual(result, b'{"a":[0,true,null,"/"],"\\ue000":"\\u007f","\\ud83d\\ude00":"\\u00e9"}')
        for invalid in (Decimal(1), 2**53, -(2**53), 1.0, "\udfff"):
            self.assert_refusal("EP_CANONICAL_DOMAIN", native.canonical_artifact_bytes, invalid)

    def test_affine_units_and_frame(self):
        source = library()
        self.assertEqual(native.convert_quantity(90, source, "speed", "kilometresPerHour",
                                                 "metresPerSecond"), 25)
        self.assertEqual(native.convert_quantity(0, source, "temperature", "celsius", "kelvin"),
                         Fraction(5463, 20))
        self.assert_refusal("VALUE_DIMENSION", native.convert_quantity, 90, source, "speed",
                            "kilometresPerHour", "kelvin")
        self.assert_refusal("VALUE_DIMENSION", native.convert_quantity, 90, source, "speed",
                            "kilometresPerHour", "metresPerSecond", source_frame="reference",
                            target_frame="another")
        source["units"][2]["scale"] = ratio(2)
        self.assert_refusal("SEM_CANONICAL_UNIT", native.convert_quantity, 90, source, "speed",
                            "kilometresPerHour", "metresPerSecond")

    def test_measurement_conversion_preserves_absolute_uncertainty(self):
        src = library()
        cases = [
            (ratio(0), ratio(1, 5), "temperature", "celsius", "kelvin",
             ratio(5463, 20), ratio(1, 5)),
            (ratio(90), ratio(9, 5), "speed", "kilometresPerHour", "metresPerSecond",
             ratio(25), ratio(1, 2)),
            (ratio(25), ratio(1, 2), "speed", "metresPerSecond", "kilometresPerHour",
             ratio(90), ratio(9, 5)),
            (ratio(0), ratio(0), "temperature", "celsius", "kelvin",
             ratio(5463, 20), ratio(0)),
            (ratio(0), ratio(2**64 - 1), "speed", "metresPerSecond", "kilometresPerHour",
             ratio(0), ratio((2**64 - 1) * 18 // 5)),
        ]
        for value, uncertainty, quantity, source, target, expected, expected_uncertainty in cases:
            with self.subTest(quantity=quantity, uncertainty=uncertainty):
                self.assertEqual(native.convert_measurement(value, uncertainty, src, quantity, source, target),
                                 {"value": expected, "absoluteUncertainty": expected_uncertainty})
        for bad in (ratio(-1), ratio(0, 2), ratio(2**64), ratio(1, 0)):
            self.assert_refusal("VALUE_RATIONAL", native.convert_measurement, ratio(0), bad,
                                src, "temperature", "celsius", "kelvin")
        self.assert_refusal("VALUE_DIMENSION", native.convert_measurement, ratio(90), ratio(1),
                            src, "speed", "kilometresPerHour", "kelvin")
        self.assert_refusal("VALUE_DIMENSION", native.convert_measurement, ratio(90), ratio(1),
                            src, "speed", "kilometresPerHour", "metresPerSecond",
                            source_frame="reference", target_frame="another")

    def test_measurement_wire_bounds_refuse_loss_without_altering_exact_conversion(self):
        src = library()
        maximum = 2**64 - 1
        for value, uncertainty in (
            (ratio(-(2**63)), ratio(maximum)),
            (ratio(2**63 - 1, maximum), ratio(1, maximum)),
            (ratio(0), ratio(0)),
        ):
            with self.subTest(value=value, uncertainty=uncertainty):
                self.assertEqual(native.convert_measurement_wire(value, uncertainty, src,
                                                                 "speed", "metresPerSecond",
                                                                 "metresPerSecond"),
                                 {"value": value, "absoluteUncertainty": uncertainty})
        self.assertEqual(native.convert_measurement_wire(ratio(0), ratio(1, 5), src,
                                                        "temperature", "celsius", "kelvin"),
                         {"value": ratio(5463, 20), "absoluteUncertainty": ratio(1, 5)})
        for value, uncertainty, source, target in (
            (ratio(2**63 - 1), ratio(0), "metresPerSecond", "kilometresPerHour"),
            (ratio(-(2**63)), ratio(0), "metresPerSecond", "kilometresPerHour"),
            (ratio(0), ratio(maximum), "metresPerSecond", "kilometresPerHour"),
            (ratio(1, maximum), ratio(0), "kilometresPerHour", "metresPerSecond"),
            (ratio(0), ratio(1, maximum), "kilometresPerHour", "metresPerSecond"),
        ):
            with self.subTest(value=value, uncertainty=uncertainty):
                self.assertIsInstance(native.convert_measurement(value, uncertainty, src, "speed",
                                                                 source, target), dict)
                self.assert_refusal("VALUE_OVERFLOW", native.convert_measurement_wire, value,
                                    uncertainty, src, "speed", source, target)
        self.assert_refusal("VALUE_RATIONAL", native.convert_measurement_wire, ratio(2**63),
                            ratio(0), src, "speed", "metresPerSecond", "kilometresPerHour")
        self.assert_refusal("VALUE_DIMENSION", native.convert_measurement_wire, ratio(1),
                            ratio(0), src, "speed", "metresPerSecond", "kelvin")

    def test_fixed_rounding_and_bound(self):
        self.assertEqual(native.fixed_value("15", FIXED), 1)
        self.assertEqual(native.fixed_raw(Fraction(-11, 20), FIXED), "0")
        self.assertEqual(native.fixed_raw(Fraction(-13, 20), FIXED), "-2")
        self.assertEqual(native.fixed_raw(Fraction(-11, 20), dict(FIXED, rounding="floor")), "-1")
        self.assert_refusal("VALUE_FRACTION", native.fixed_raw, Fraction(1, 20),
                            dict(FIXED, rounding="reject"))
        self.assert_refusal("VALUE_OVERFLOW", native.fixed_raw, 4000, FIXED)

    def test_fixed_storage_reencoding_exact_intermediate(self):
        wide = dict(FIXED, storage="uint64", scale=ratio(1), offset=ratio(0))
        half = dict(wide, scale=ratio(1, 2))
        maximum = "18446744073709551615"
        self.assertEqual(native.reencode_fixed(maximum, wide, wide), maximum)
        self.assertEqual(native.reencode_fixed(maximum, half, wide), "9223372036854775808")
        signed = dict(half, storage="int64")
        target = dict(wide, storage="int64")
        self.assertEqual(native.reencode_fixed("-3", signed, target), "-2")
        self.assertEqual(native.reencode_fixed("-1", signed, target), "0")
        self.assertEqual(native.reencode_fixed("-1", signed, dict(target, rounding="floor")), "-1")
        self.assert_refusal("VALUE_FRACTION", native.reencode_fixed, "1", half,
                            dict(wide, rounding="reject"))
        self.assert_refusal("VALUE_OVERFLOW", native.reencode_fixed, maximum, wide, target)
        self.assert_refusal("VALUE_INTEGER", native.reencode_fixed, "18446744073709551616", wide, wide)

    def test_bounded_text_and_bytes(self):
        self.assertEqual(native.bounded_text("é", 2), "é")
        self.assert_refusal("VALUE_LENGTH", native.bounded_text, "é", 1)
        self.assertEqual(native.bounded_bytes([0, 1, 255], 3), b'\x00\x01\xff')
        self.assert_refusal("VALUE_LENGTH", native.bounded_bytes, [0, 1, 255], 2)
        for value in (True, Decimal("1.0"), 1.0):
            self.assert_refusal("VALUE_TYPE", native.bounded_bytes, [value], 1)

    def test_case_adapter_uses_input_not_expected_output(self):
        sample = library()
        vector = {"kind": "fixed-encode", "type": "sampleFixed", "input": ratio(-11, 20),
                  "rounding": "floor", "expect": "deliberately wrong"}
        self.assertEqual(native.evaluate_semantic_value_case(sample, vector), "-1")
        self.assertEqual(sample["types"][0]["rounding"], "nearest-even")
        self.assertEqual(native.evaluate_semantic_value_case(sample, {
            "kind": "boundedText", "type": "label", "input": "é", "maxUtf8Bytes": 1,
        }), "VALUE_LENGTH")
        self.assertEqual(native.evaluate_semantic_value_case(sample, {
            "kind": "not-implemented",
        }), "UNSUPPORTED_CASE")


if __name__ == "__main__":
    unittest.main()
