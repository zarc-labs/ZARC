# SPDX-License-Identifier: Apache-2.0
"""WP04 unit/range dependency pins for named scalars, properties, events and streams.

`specification/core.md` (pinned 6.0.0 bytes, line 66 and the OAIF2-084-adjacent value rules)
states: a declared unit MUST be paired with an explicit inclusive range bound; a member may
inherit both unit and range from a named scalar; a locally stated unit requires a local range and
must match any inherited unit; a local range may narrow or equal but never widen the inherited
bounds; unit codes are opaque and compared by exact, case-sensitive equality; conversions require
a mapping (an authorized transformation with proof), not a silent numeric step.

Every guard lives in `validate.py` (the schema's if/then legs) or `model.py` (exact arithmetic).
No test in `tests/` fired any of them before this file. Each test names the assertion that turns
red when its guard is removed. Fixtures are labelled fixtures built on the pinned example bytes.
"""
from __future__ import annotations

import copy
import re
import sys
import unittest
from fractions import Fraction
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from engineering.integration.oaif import authority, contracts, model  # noqa: E402
from engineering.integration.oaif.validate import validate as structural_validate  # noqa: E402

ALIAS = {"kind": "scalar", "base": "float32", "unit": "Cel", "range": ["-40", "85"]}
NUMERIC_ALIAS = {"kind": "scalar", "base": "int8", "range": ["-128", "127"]}


def _interface(types, members):
    return {"format": "oaif/3.0.0", "id": "org.example.wp04.units", "version": "1.0.0",
            "description": "WP04 fixture (labelled fixture).",
            "types": copy.deepcopy(types), "members": copy.deepcopy(members)}


class UnitRequiresRangeTests(unittest.TestCase):
    def _branch(self, container: str, kind: str) -> dict:
        grammar = contracts.schema("interface")
        for branch in grammar["$defs"][container]["oneOf"]:
            if branch.get("properties", {}).get("kind", {}).get("const") == kind:
                # Re-attach the grammar's $defs so the branch's local $refs resolve when the
                # branch is validated on its own.
                return {"$defs": grammar["$defs"], **branch}
        self.fail(f"the pinned grammar has no {kind} branch anymore")

    def test_local_unit_without_local_range_is_refused_on_every_declaring_kind(self):
        cases = {
            "scalar": ("namedType", {"kind": "scalar", "base": "float32", "unit": "Cel"}),
            "property": ("member", {"kind": "property", "type": "float32", "access": "read",
                                    "unit": "Cel"}),
            "event": ("member", {"kind": "event", "type": "float32", "unit": "Cel"}),
            "stream": ("member", {"kind": "stream", "type": "float32", "unit": "Cel"}),
        }
        for kind, (container, instance) in cases.items():
            with self.subTest(kind=kind):
                errors = structural_validate(instance, self._branch(container, kind))
                # RED guard: the if/then (unit present -> range required) leg of the pinned
                # grammar executed by validate.py's if/then applicator.
                self.assertIn("required: missing 'range'", " ".join(errors))

    def test_the_full_document_is_refused_not_admitted(self):
        # The declaration route must also refuse; the branch-level diagnostic is pinned above.
        types = {"Temp": {"kind": "scalar", "base": "float32", "unit": "Cel"}}
        members = {"m": {"kind": "property", "type": "float32", "access": "read", "unit": "Cel"}}
        self.assertEqual(contracts.validate_declaration(_interface(types, members))["status"],
                         "INVALID")


class InheritanceAndConflictTests(unittest.TestCase):
    def setUp(self):
        self.registry = model.profile_registry(authority.profiles())

    def findings(self, types, members):
        return model.interface_findings(_interface(types, members), self.registry)

    def test_member_may_inherit_both_unit_and_range(self):
        # RED guard: absent unit/range being read as a conflict; the inheritance silence is the
        # behaviour the specification declares and the finding list proves it.
        self.assertEqual(self.findings({"Temp": ALIAS},
                                       {"m": {"kind": "property", "type": "Temp", "access": "read"}}),
                         [])

    def test_event_and_stream_inherit_the_same_way(self):
        for kind in ("event", "stream"):
            with self.subTest(kind=kind):
                self.assertEqual(self.findings({"Temp": ALIAS},
                                               {"m": {"kind": kind, "type": "Temp"}}), [])

    def test_locally_stated_unit_conflicts_with_inherited_unit(self):
        for kind in ("property", "event", "stream"):
            with self.subTest(kind=kind):
                member = {"kind": kind, "type": "Temp", "unit": "K", "range": ["-40", "85"]}
                if kind == "property":
                    member["access"] = "read"
                findings = self.findings({"Temp": ALIAS}, {"m": member})
                # RED guard: the exact-equality unit comparison in interface_findings.
                self.assertIn("members.m: member unit conflicts with the named type", findings)

    def test_unit_codes_are_opaque_and_case_sensitive(self):
        # "C" is the same dimension as "Cel" to a human and a conflict to this specification;
        # nothing may reconcile them without an admitted registry (required_extensions path).
        findings = self.findings({"Temp": ALIAS},
                                {"m": {"kind": "property", "type": "Temp", "access": "read",
                                       "unit": "cel", "range": ["-40", "85"]}})
        self.assertIn("members.m: member unit conflicts with the named type", findings)

    def test_local_range_equal_to_alias_bounds_is_kept(self):
        # RED guard: a strict-inequality flip in the widening test would reject equal bounds.
        self.assertEqual(self.findings(
            {"Temp": ALIAS},
            {"m": {"kind": "property", "type": "Temp", "access": "read",
                   "unit": "Cel", "range": ["-40", "85"]}}), [])

    def test_local_range_may_narrow_the_alias_bounds(self):
        self.assertEqual(self.findings(
            {"Temp": ALIAS},
            {"m": {"kind": "property", "type": "Temp", "access": "read",
                   "unit": "Cel", "range": ["0", "50"]}}), [])

    def test_local_range_widening_is_refused(self):
        findings = self.findings(
            {"Temp": ALIAS},
            {"m": {"kind": "property", "type": "Temp", "access": "read",
                   "unit": "Cel", "range": ["-41", "85"]}})
        # RED guard: the containment comparison in interface_findings.
        self.assertIn("members.m: member range widens the named type range", findings)

    def test_reversed_endpoints_are_refused(self):
        findings = self.findings(
            {"Temp": ALIAS},
            {"m": {"kind": "property", "type": "Temp", "access": "read",
                   "unit": "Cel", "range": ["85", "-40"]}})
        self.assertTrue(any("range endpoints reversed" in f for f in findings), findings)

    def test_degenerate_inclusive_single_value_range_is_accepted(self):
        # endpoints equal => exactly one admissible value; core.md admits it (uniqueItems false).
        self.assertEqual(self.findings(
            {"Temp": ALIAS},
            {"m": {"kind": "property", "type": "Temp", "access": "read",
                   "unit": "Cel", "range": ["20", "20"]}}), [])

    def test_unit_or_range_on_a_non_numeric_scalar_is_refused(self):
        findings = self.findings(
            {"Flag": {"kind": "scalar", "base": "bool"}},
            {"m": {"kind": "property", "type": "Flag", "access": "read", "unit": "Cel",
                   "range": ["0", "1"]}})
        self.assertIn("members.m: unit/range requires a numeric scalar", findings)

    def test_integer_word_limits_and_integrality_are_enforced(self):
        for endpoints, needle in ((["-129", "0"], "not representable by int8"),
                                  (["0.5", "1"], "not representable by int8")):
            with self.subTest(endpoints=endpoints):
                findings = self.findings(
                    {"N": NUMERIC_ALIAS},
                    {"m": {"kind": "property", "type": "int8", "access": "read",
                           "unit": "cnt", "range": endpoints}})
                self.assertTrue(any(needle in f for f in findings), findings)


class ExactTokenTests(unittest.TestCase):
    def test_canonical_decimals_and_reduced_rationals_are_exact(self):
        for token, want in (("-40", Fraction(-40)), ("0.5", Fraction(1, 2)),
                            ("-1/3", Fraction(-1, 3)), ("22/7", Fraction(22, 7)),
                            ("0", Fraction(0)), ("140", Fraction(140))):
            self.assertEqual(model.exact_value(token, "$"), want)

    def test_noncanonical_endpoint_forms_are_refused(self):
        for token in ("+1", "01", "-0", "1.50", "1.", ".5", "2/4", "3/1", "1/0", "1e3",
                      "0x10", "-00", "1.0"):
            with self.subTest(token=token):
                with self.assertRaises(model.ModelError):
                    model.exact_value(token, "$")

    def test_endpoints_must_be_quoted_strings_not_structural_numbers(self):
        with self.assertRaises(model.ModelError) as caught:
            model.exact_value(40, "$")
        self.assertIn("quoted exact strings", str(caught.exception))


class NoSilentConversionTests(unittest.TestCase):
    def test_the_package_exposes_no_unit_conversion_surface(self):
        # core.md: conversions require a mapping with proof. The consumer therefore offers no
        # conversion at all; a new `convert_*`/`ucum` symbol in the validation code is a drift.
        package = Path(model.__file__).parent
        offenders = []
        for name in ("model.py", "contracts.py", "validate.py", "canonical.py", "yaml_subset.py"):
            text = (package / name).read_text(encoding="utf-8")
            offenders.extend(f"{name}:{line}" for line in text.splitlines()
                             if re.search(r"def\s+\w*(convert|ucum|translate_unit)\w*", line,
                                          re.IGNORECASE))
        self.assertEqual(offenders, [])

    def test_a_mapping_claim_needs_evidence_not_an_assumed_conversion(self):
        interface = contracts.example("examples/temperature.json")
        binding = copy.deepcopy(contracts.example("examples/temperature.binding.json"))
        entry = binding["members"]["temperature"]
        entry.update({"target": "can.temperature", "classification": "exact", "losses": [],
                      "evidence_refs": []})
        findings = model.binding_findings(interface, binding)
        # RED guard: the exact-needs-evidence obligation in binding_findings.
        self.assertIn("binding.members.temperature: exact/conditional proposals need an "
                      "evidence reference", findings)
        entry["evidence_refs"] = ["urn:example:rounding-proof"]
        self.assertEqual(model.binding_findings(interface, binding), [])


if __name__ == "__main__":
    unittest.main()
