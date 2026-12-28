# SPDX-License-Identifier: Apache-2.0
"""The pinned portable review-value profile, executed by the product rather than by the suite.

Row f of `docs/governance/wp13-paired-matrix-2026-12-28.json` recorded that the published R11 pair
was separated by a rule written inside `tests/test_wp13_semantic_cases.py`, because the product
structurally admits `{"value": "xyz"}`: `schemas/value.schema.json` types `value` as
"object | array | string | boolean | null" and does not look inside the string. This file executes
the same pair through `src/engineering/integration/oaif/review_values.py`, so the refusal is a
product behaviour with a product diagnostic.

The corpus payloads and the baseline contract are read from the digest-pinned bytes; the extra
patterns below are the pinned prose's own examples and the IEEE formats that prose names. Synthetic
contracts appear only where the rule being graded is a selection rule, and each says so.
"""
from __future__ import annotations

import copy
import importlib
import json
import pathlib
import sys
import unittest
from fractions import Fraction

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

C = importlib.import_module("engineering.integration.oaif.conformance")
RV = importlib.import_module("engineering.integration.oaif.review_values")

CONTRACT = REPO / "src" / "engineering" / "integration" / "oaif" / "contract"
CASES = json.loads((CONTRACT / "conformance" / "semantic-cases.json").read_text("utf-8"))
CASES = CASES["cases"] if isinstance(CASES, dict) else CASES
BY_ID = {case["id"]: case for case in CASES}
BASELINE = BY_ID["R1-positive"]["input"]


class PublishedPairTests(unittest.TestCase):
    def test_the_published_value_pair_is_separated_by_the_product(self) -> None:
        positive = RV.review_value_review(BASELINE, BY_ID["R11-positive"]["input"])
        negative = RV.review_value_review(BASELINE, BY_ID["R11-negative"]["input"])
        for case, result in ((BY_ID["R11-positive"], positive), (BY_ID["R11-negative"], negative)):
            self.assertEqual({"ACCEPT": "REVIEW_VALUE_CONSISTENT",
                              "REFUSE": "REVIEW_VALUE_REFUSED"}[case["result"]], result["status"],
                             f"{case['id']}: the review-value leg no longer reproduces the corpus")
        self.assertIn("float32", " ".join(negative["findings"]))
        self.assertIn("hex", " ".join(negative["findings"]))

    def test_the_profile_states_its_own_worked_example(self) -> None:
        """specification/review-values.md: "For example float32 41a00000 is 20"."""
        self.assertEqual(str(RV.decode_float("41a00000", "float32")), "20")
        self.assertEqual(RV.review_value_review(
            BASELINE, {"format": "oaif.value/4.0.0", "member": "temperature",
                       "value": "41a00000"})["exact_value"], "20")

    def test_the_pinned_bytes_still_are_the_pinned_bytes(self) -> None:
        self.assertEqual(C.verify_pinned_bytes(), [],
                         "refusing to grade review values against a drifted corpus")


class FloatEncodingTests(unittest.TestCase):
    def test_each_named_format_decodes_to_the_exact_rational_the_profile_asks_for(self) -> None:
        for text, kind, want in (("3c00", "float16", 1), ("4000000000000000", "float64", 2),
                                 ("41a0", "bfloat16", 20), ("c0000000", "float32", -2),
                                 ("00000000", "float32", 0), ("3f000000", "float32", Fraction(1, 2)),
                                 ("00800000", "float32", Fraction(1, 2 ** 126))):
            with self.subTest(pattern=text, kind=kind):
                self.assertEqual(RV.decode_float(text, kind), Fraction(want))

    def test_the_smallest_subnormal_is_the_one_the_layout_implies(self) -> None:
        self.assertEqual(RV.decode_float("00000001", "float32"), Fraction(1, 2 ** 149))

    def test_the_exceptional_value_policy_is_enforced(self) -> None:
        """The table row: "nonfinite and negative zero rejected"; positive zero is admitted."""
        for text in ("7f800000", "ff800000", "7fc00000"):
            with self.subTest(pattern=text):
                with self.assertRaises(RV.ReviewValueError) as caught:
                    RV.decode_float(text, "float32")
                self.assertIn("nonfinite", str(caught.exception))
        with self.assertRaises(RV.ReviewValueError) as caught:
            RV.decode_float("80000000", "float32")
        self.assertIn("negative zero", str(caught.exception))
        self.assertEqual(RV.decode_float("00000000", "float32"), 0)

    def test_the_lexical_law_is_lowercase_fixed_width(self) -> None:
        for text in ("41A00000", "41a0000", "41a000000", "0x41a00000", "-41a00000", "xyz"):
            with self.subTest(value=text):
                with self.assertRaises(RV.ReviewValueError):
                    RV.decode_float(text, "float32")


class SelectionAndRangeTests(unittest.TestCase):
    def test_a_member_applies_its_declared_range(self) -> None:
        """temperature is float32 with range [-40, 85] in the pinned baseline contract."""
        self.assertEqual(BASELINE["members"]["temperature"]["range"], ["-40", "85"])
        over = RV.review_value_review(BASELINE, {"format": "oaif.value/4.0.0",
                                                "member": "temperature", "value": "42c80000"})
        self.assertEqual(over["status"], "REVIEW_VALUE_REFUSED")
        self.assertIn("range", " ".join(over["findings"]))

    def test_control_the_range_leg_is_live_not_decorative(self) -> None:
        unbounded = copy.deepcopy(BASELINE)
        del unbounded["members"]["temperature"]["range"]
        self.assertEqual(RV.review_value_review(
            unbounded, {"format": "oaif.value/4.0.0", "member": "temperature",
                        "value": "42c80000"})["status"], "REVIEW_VALUE_CONSISTENT")

    def test_a_quantity_may_not_arrive_as_a_json_number(self) -> None:
        result = RV.review_value_review(BASELINE, {"format": "oaif.value/4.0.0",
                                                  "member": "temperature", "value": 20})
        self.assertEqual(result["status"], "REVIEW_VALUE_REFUSED")
        self.assertIn("quoted string", " ".join(result["findings"]))

    def test_an_unknown_member_is_an_error_rather_than_a_pass(self) -> None:
        with self.assertRaises(RV.ReviewValueError):
            RV.review_value_review(BASELINE, {"format": "oaif.value/4.0.0", "member": "nope",
                                             "value": "41a00000"})

    def test_a_selection_may_name_exactly_one_of_type_and_member(self) -> None:
        for document in ({"format": "oaif.value/4.0.0", "member": "temperature", "type": "float32",
                          "value": "41a00000"},
                         {"format": "oaif.value/4.0.0", "value": "41a00000"}):
            with self.subTest(keys=sorted(document)):
                with self.assertRaises(RV.ReviewValueError):
                    RV.review_value_review(BASELINE, document)

    def test_a_selection_naming_an_operation_is_refused(self) -> None:
        """Synthetic contract: the profile allows only property, event or stream selections."""
        contract = {"id": "org.example.synthetic", "members": {"op": {"kind": "operation",
                                                                     "type": "float32"}}}
        with self.assertRaises(RV.ReviewValueError) as caught:
            RV.review_value_review(contract, {"format": "oaif.value/4.0.0", "member": "op",
                                            "value": "41a00000"})
        self.assertIn("operation", str(caught.exception))

    def test_a_type_selection_skips_the_member_range_and_still_grades_the_encoding(self) -> None:
        good = RV.review_value_review(BASELINE, {"format": "oaif.value/4.0.0", "type": "float32",
                                                 "value": "42c80000"})
        self.assertEqual(good["status"], "REVIEW_VALUE_CONSISTENT")
        self.assertEqual(good["primitive"], "float32")


class IntegerAndCoverageTests(unittest.TestCase):
    def test_integer_rows_are_canonical_decimal_inside_the_primitive_domain(self) -> None:
        contract = {"id": "org.example.synthetic", "members": {
            "u": {"kind": "property", "type": "uint8"}, "i": {"kind": "property", "type": "int8"}}}
        for member, value, want in (("u", "255", True), ("u", "256", False), ("u", "007", False),
                                    ("i", "-128", True), ("i", "-129", False), ("i", "+1", False)):
            with self.subTest(member=member, value=value):
                result = RV.review_value_review(contract, {"format": "oaif.value/4.0.0",
                                                          "member": member, "value": value})
                self.assertEqual(result["status"] == "REVIEW_VALUE_CONSISTENT", want,
                                 result["findings"])

    def test_named_types_are_declared_unevaluated_instead_of_passed(self) -> None:
        """The honesty leg: a clean answer for a structure this build never inspected is a claim."""
        contract = {"id": "org.example.synthetic", "types": {"p": {"kind": "record", "fields": {}}},
                    "members": {}}
        result = RV.review_value_review(contract, {"format": "oaif.value/4.0.0", "type": "p",
                                                  "value": {}})
        self.assertEqual(result["status"], "REVIEW_VALUE_NOT_EVALUATED")
        self.assertEqual(result["declared_kind"], "record")
        self.assertEqual(result["findings"], [],
                         "an unevaluated leg must not be reported as a refusal either")
        self.assertEqual(RV.review_value_findings(contract, {"format": "oaif.value/4.0.0",
                                                            "type": "p", "value": {}}), [])

    def test_neither_leg_claims_conformance_or_authorization(self) -> None:
        result = RV.review_value_review(BASELINE, BY_ID["R11-positive"]["input"])
        self.assertEqual(result["conformance_claim"], "NONE")
        self.assertEqual(result["authorization_claim"], "NONE")


if __name__ == "__main__":
    unittest.main()
