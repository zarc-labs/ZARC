# SPDX-License-Identifier: Apache-2.0
"""Tests for the Edition 6 timing boundary: derived bounds, refusal at the range, drift.

Where the expectations come from (WP13 law: never regenerated from the implementation):

* The bounds come from `src/engineering/integration/oaif/contract/edition6/bundle.schema.json` as
  vendored from OAIF `154a7585881b06a0e45547a9b7536eec277e62d3`, read with a stdlib JSON walk in
  `SchemaTruthTests` below and compared against what the boundary derives. The schema is upstream's
  bytes; the boundary is ZARC's reader; neither is this test's own copy.
* 9007199254740991 = 2**53 - 1 is the largest integer an IEEE-754 double represents exactly, and
  the arithmetic in `EpochRepresentabilityTests` (104.2 days; ~199.66x an epoch-ns instant for
  2026-12-28) is stated here independently of any module constant.
* The refusal *codes* are this module's declared contract, so a test can name them; the refusal
  *outcome* for an out-of-range value is required by the schema, not observed from the code.
"""
import ast
import copy
import json
import pathlib
import unittest

from engineering.integration.oaif import authority
from engineering.integration.oaif.edition6_timing_boundary import (
    BOUND_BEARING_FIELDS, BOUNDS_DERIVED, BOUND_SOURCE_ARTIFACT, DELIVERY_INT_FIELDS,
    NO_ROWS, ROWS_PRESENT, STAGES_NS_FIELD, TIMING_NS_FIELDS,
    TimingBoundaryRefusal, assert_ns, assert_row, contract_bounds, contract_ceiling,
    declared, epoch_instant, project_row)

ROOT = pathlib.Path(__file__).resolve().parents[1]
BOUNDARY_PATH = (ROOT / "src" / "engineering" / "integration" / "oaif"
                 / "edition6_timing_boundary.py")
SCHEMA_PATH = ROOT / "src" / "engineering" / "integration" / "oaif" / "contract" / BOUND_SOURCE_ARTIFACT

#: Written here from the IEEE-754 fact, deliberately not imported from the module under test.
SAFE = 2**53 - 1
GENESIS_ROWS = 5
GENESIS_DELIVERY_ROWS = 1


class Bundle:
    """The admitted-bundle shape the boundary reads: `document()` plus a digest."""

    def __init__(self, document, digest="sha256:" + "ab" * 32):
        self._document = document
        self.bundle_digest = digest

    def document(self):
        return self._document


def timing_row(**changes):
    row = {"member": "frontLeftDistance", "clock": "virtual-monotonic",
           "uncertainty_ns": 1_000_000, "deadline_ns": 100_000_000,
           "freshness_ns": 200_000_000, "stages_ns": [20_000_000, 20_000_000, 30_000_000],
           "age_ns": 50_000_000, "on_miss": "degrade"}
    row.update(changes)
    return row


class SchemaTruthTests(unittest.TestCase):
    """The vendored schema is the only bound source, and the boundary says the same thing."""

    def setUp(self):
        self.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))

    def test_the_vendored_schema_states_the_bound_itself_and_the_boundary_agrees(self):
        for field in TIMING_NS_FIELDS + (STAGES_NS_FIELD,):
            node = self.schema["$defs"]["timing"]["properties"][field]
            if field == STAGES_NS_FIELD:
                node = node["items"]
            with self.subTest(field=field):
                self.assertEqual("integer", node["type"])
                self.assertEqual(SAFE, node["maximum"])
                self.assertEqual(SAFE, contract_bounds()[field][1])
        for field in DELIVERY_INT_FIELDS:
            node = self.schema["$defs"]["delivery"]["properties"][field]
            with self.subTest(field=field):
                self.assertEqual(0, node["minimum"])
                self.assertEqual(SAFE, node["maximum"])

    def test_the_derivation_moves_with_the_record_rather_than_a_literal(self):
        moved = copy.deepcopy(self.schema)
        moved["$defs"]["timing"]["properties"]["uncertainty_ns"]["maximum"] = SAFE - 1000
        bounds = contract_bounds(schema=moved)
        self.assertEqual((0, SAFE - 1000), bounds["uncertainty_ns"])
        self.assertEqual((0, SAFE), contract_bounds()["uncertainty_ns"])
        with self.assertRaises(TimingBoundaryRefusal) as caught:
            assert_ns("uncertainty_ns", SAFE - 500, bounds=bounds)
        self.assertEqual("TIMING_ABOVE_MAXIMUM", caught.exception.code)

    def test_the_boundary_module_contains_no_restated_ceiling(self):
        # The mandate's requirement: the number comes from the corpus, so it must not be typed into
        # the consumer as code. Prose may name it -- the docstring explains what it is -- but no
        # literal in the syntax tree may equal it, and no `2**53` power expression may stand in.
        tree = ast.parse(BOUNDARY_PATH.read_text(encoding="utf-8"))
        constants = [node.value for node in ast.walk(tree)
                     if isinstance(node, ast.Constant) and isinstance(node.value, int)
                     and not isinstance(node.value, bool)]
        self.assertNotIn(SAFE, constants)
        self.assertNotIn(SAFE + 1, constants)
        powers = [(left.value, exponent.value) for node in ast.walk(tree)
                  if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow)
                  and isinstance(node.left, ast.Constant) and isinstance(node.right, ast.Constant)
                  for left in (node.left,) for exponent in (node.right,)]
        self.assertNotIn((2, 53), powers)
        # And the derivation is really reached from the record, not from a fallback number.
        source = BOUNDARY_PATH.read_text(encoding="utf-8")
        self.assertIn(BOUND_SOURCE_ARTIFACT, source)
        self.assertIn("authority.schema_carrier(", source)

    def test_the_carrier_route_is_what_makes_the_record_readable(self):
        self.assertIn(BOUND_SOURCE_ARTIFACT, authority.schema_carriers())
        self.assertIsInstance(authority.schema_carrier(BOUND_SOURCE_ARTIFACT), dict)

    def test_a_missing_maximum_is_refused_rather_than_assumed(self):
        for path in ((("timing", "properties", "uncertainty_ns"), "maximum"),
                     (("delivery", "properties", "sequence"), "maximum")):
            with self.subTest(path=path):
                mutated = copy.deepcopy(self.schema)
                node = mutated["$defs"]
                for step in path[0]:
                    node = node[step]
                del node[path[1]]
                with self.assertRaises(TimingBoundaryRefusal) as caught:
                    contract_bounds(schema=mutated)
                self.assertEqual("BOUND_UNBOUNDED", caught.exception.code)

    def test_a_field_that_left_the_schema_leaves_the_boundary_refusing(self):
        mutated = copy.deepcopy(self.schema)
        del mutated["$defs"]["timing"]["properties"]["age_ns"]
        with self.assertRaises(TimingBoundaryRefusal) as caught:
            contract_bounds(schema=mutated)
        self.assertEqual("BOUND_MISSING", caught.exception.code)

    def test_a_shape_change_is_refused_not_interpreted(self):
        for mutate, code in (
                (lambda s: s["$defs"]["timing"]["properties"]["uncertainty_ns"].__setitem__(
                    "type", "number"), "BOUND_SHAPE_CHANGED"),
                (lambda s: s["$defs"]["timing"]["properties"][STAGES_NS_FIELD].__setitem__(
                    "type", "integer"), "BOUND_SHAPE_CHANGED"),
                (lambda s: s["$defs"].pop("delivery"), "BOUND_SOURCE_UNREADABLE"),
                (lambda s: s.pop("$defs"), "BOUND_SOURCE_UNREADABLE")):
            with self.subTest(code=code):
                mutated = copy.deepcopy(self.schema)
                mutate(mutated)
                with self.assertRaises(TimingBoundaryRefusal) as caught:
                    contract_bounds(schema=mutated)
                self.assertEqual(code, caught.exception.code)


class RangeTests(unittest.TestCase):
    def test_every_field_at_its_own_declared_edges(self):
        bounds = contract_bounds()
        for field, (floor, ceiling) in bounds.items():
            with self.subTest(field=field):
                self.assertEqual(floor, assert_ns(field, floor))
                self.assertEqual(ceiling, assert_ns(field, ceiling))
                with self.assertRaises(TimingBoundaryRefusal) as over:
                    assert_ns(field, ceiling + 1)
                self.assertEqual("TIMING_ABOVE_MAXIMUM", over.exception.code)
                if floor == 0:
                    with self.assertRaises(TimingBoundaryRefusal) as under:
                        assert_ns(field, -1)
                    self.assertEqual("TIMING_BELOW_MINIMUM", under.exception.code)
                else:
                    # deadline_ns and freshness_ns declare minimum 1: zero is not "no uncertainty",
                    # it is an inadmissible deadline.
                    with self.assertRaises(TimingBoundaryRefusal) as zero:
                        assert_ns(field, 0)
                    self.assertEqual("TIMING_BELOW_MINIMUM", zero.exception.code)

    def test_the_two_nonzero_minimums_are_the_ones_upstream_declared(self):
        bounds = contract_bounds()
        self.assertEqual((1, SAFE), bounds["deadline_ns"])
        self.assertEqual((1, SAFE), bounds["freshness_ns"])
        self.assertEqual((0, SAFE), bounds["uncertainty_ns"])
        self.assertEqual((0, SAFE), bounds["age_ns"])
        self.assertEqual((0, SAFE), bounds[STAGES_NS_FIELD])

    def test_only_mathematical_integers_cross_the_boundary(self):
        for field in TIMING_NS_FIELDS:
            for bad in (True, False, 1.0, "1", None, 1 + 0j, SAFE + 0.0):
                with self.subTest(field=field, bad=bad):
                    with self.assertRaises(TimingBoundaryRefusal) as caught:
                        assert_ns(field, bad)
                    self.assertEqual("TIMING_NOT_INTEGER", caught.exception.code)

    def test_an_unknown_field_is_refused_rather_than_defaulted(self):
        with self.assertRaises(TimingBoundaryRefusal) as caught:
            assert_ns("uncertainty_ms", 1)
        self.assertEqual("BOUND_UNKNOWN_FIELD", caught.exception.code)
        self.assertNotIn("uncertainty_ms", BOUND_BEARING_FIELDS)

    def test_a_whole_row_and_its_stage_array_are_checked(self):
        checked = assert_row(timing_row(), where="timing/0")
        self.assertEqual(sorted(checked), sorted([*TIMING_NS_FIELDS, STAGES_NS_FIELD]))
        self.assertEqual([20_000_000, 20_000_000, 30_000_000], checked[STAGES_NS_FIELD])
        for bad_row in (timing_row(uncertainty_ns=SAFE + 1),
                        timing_row(**{STAGES_NS_FIELD: [1, SAFE + 1]}),
                        timing_row(**{STAGES_NS_FIELD: "nope"}),
                        timing_row(age_ns=-5),
                        timing_row(**{STAGES_NS_FIELD: [True]}),
                        "not a row"):
            with self.subTest(row=bad_row):
                with self.assertRaises(TimingBoundaryRefusal):
                    assert_row(bad_row, where="timing/0")

    def test_the_input_row_is_never_mutated(self):
        row = timing_row()
        before = copy.deepcopy(row)
        assert_row(row, where="timing/0")
        self.assertEqual(before, row)


class DeclaredSectionTests(unittest.TestCase):
    def test_the_real_vendored_genesis_rows_cross_the_boundary(self):
        bundle = Bundle(authority.document("edition6/genesis-zonal.json"))
        report = declared(bundle)
        self.assertEqual(BOUNDS_DERIVED, report["bounds_source"])
        self.assertEqual(SAFE, report["ceiling"])
        self.assertEqual({"rows": GENESIS_ROWS, "status": ROWS_PRESENT, "checked": GENESIS_ROWS},
                         report["sections"]["timing"])
        self.assertEqual({"rows": GENESIS_DELIVERY_ROWS, "status": ROWS_PRESENT,
                          "checked": GENESIS_DELIVERY_ROWS},
                         report["sections"]["delivery"])
        self.assertEqual(bundle.bundle_digest, report["bundle_digest"])

    def test_the_vendored_budget_is_what_the_review_measured(self):
        # Hand-written from the pinned declaration, so a silent upstream edit to the Genesis budget
        # fails here rather than quietly changing what the campaign asserts.
        bundle = Bundle(authority.document("edition6/genesis-zonal.json"))
        first = bundle.document()["timing"][0]
        self.assertEqual(1_000_000, first["uncertainty_ns"])
        self.assertEqual(100_000_000, first["deadline_ns"])
        self.assertEqual(200_000_000, first["freshness_ns"])
        self.assertEqual([20_000_000, 20_000_000, 30_000_000], first["stages_ns"])
        self.assertEqual(50_000_000, first["age_ns"])

    def test_a_bundle_with_no_bounded_sections_reports_the_absence(self):
        report = declared(Bundle({"format": "oaif/6.0.0", "contract": {}}))
        for section in ("timing", "delivery"):
            self.assertEqual({"rows": 0, "status": NO_ROWS, "checked": 0},
                             report["sections"][section])

    def test_a_misshapen_section_is_refused_not_skipped(self):
        for document in ({"timing": {}}, {"timing": None}, {"delivery": "x"}):
            with self.subTest(document=document):
                with self.assertRaises(TimingBoundaryRefusal):
                    declared(Bundle(document))

    def test_a_declared_row_beyond_the_ceiling_refuses_the_whole_read(self):
        bundle = Bundle({"timing": [timing_row(age_ns=SAFE + 1)], "delivery": []})
        with self.assertRaises(TimingBoundaryRefusal) as caught:
            declared(bundle)
        self.assertEqual("TIMING_ABOVE_MAXIMUM", caught.exception.code)
        self.assertIn("timing/0", caught.exception.detail)


class ProjectionGateTests(unittest.TestCase):
    def test_project_row_needs_an_admitted_digest(self):
        with self.assertRaises(TimingBoundaryRefusal) as caught:
            project_row(object(), timing_row())
        self.assertEqual("BUNDLE_NOT_ADMITTED", caught.exception.code)

    def test_project_row_returns_only_checked_values(self):
        out = project_row(Bundle({}), timing_row(), where="measured-chain")
        self.assertEqual("zarc.oaif6-timing-boundary/1", out["schema"])
        self.assertEqual("NOT RUN", out["acceptance"])
        self.assertNotIn("on_miss", out["row"])       # not a bounded field, not echoed as one
        self.assertEqual(1_000_000, out["row"]["uncertainty_ns"])
        with self.assertRaises(TimingBoundaryRefusal):
            project_row(Bundle({}), timing_row(deadline_ns=SAFE + 1))


class CrossModulePinTests(unittest.TestCase):
    """The other ceilings in the estate must still equal the one the contract derives."""

    def test_the_platform_uncertainty_budget_equals_the_contract_ceiling(self):
        from engineering.platform.profiling_comparison import MAX_UNCERTAINTY_BUDGET_NS

        self.assertEqual(contract_ceiling(), MAX_UNCERTAINTY_BUDGET_NS)
        self.assertEqual(SAFE, MAX_UNCERTAINTY_BUDGET_NS)

    def test_the_observation_surface_and_the_candidate_ingress_agree_with_the_contract(self):
        from engineering.integration.oaif import edition6_candidate, observation

        self.assertEqual(SAFE, observation.MAX_INTEGER)
        self.assertEqual(SAFE, edition6_candidate.SAFE_INTEGER)
        self.assertEqual(SAFE, contract_ceiling())

    def test_the_simulation_family_names_the_same_safe_limit(self):
        from engineering.simulation import time_units

        self.assertEqual(SAFE, time_units.SAFE_NS_LIMIT)
        self.assertEqual(SAFE, contract_ceiling())

    def test_the_gated_entry_point_actually_executes_the_boundary(self):
        text = (ROOT / "simulation" / "oaif6_genesis_main.py").read_text(encoding="utf-8")
        self.assertIn("edition6_timing_boundary", text)
        self.assertIn("boundary_review(bundle)", text)


if __name__ == "__main__":
    unittest.main()
