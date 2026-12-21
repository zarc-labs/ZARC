# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.services.placement_equivalence import (
    EquivalenceError, compare_placement_executions,
)


SOURCE = "a" * 64


def execution(placement="standalone", component="filter", source=SOURCE,
              outputs=(1.0, 2.0), timing=10.0):
    return {"schema": "zarc.placement-execution/1", "component": component,
            "source_sha256": source, "placement": placement,
            "outputs": list(outputs), "timing_ms": timing}


def tolerance(output=0.01, timing=1.0):
    return {"schema": "zarc.placement-tolerance/1", "output_epsilon": output,
            "timing_epsilon_ms": timing}


class PlacementEquivalenceTests(unittest.TestCase):
    def test_equivalent_outputs_and_timing_within_tolerance(self):
        result = compare_placement_executions(
            execution(), execution(placement="distributed"),
            admitted_placements=("standalone", "consolidated", "distributed"),
            tolerance=tolerance())
        self.assertEqual(result["decision"], "EQUIVALENT")
        self.assertEqual(result["output_comparison"]["max_abs_delta"], 0.0)
        self.assertEqual(result["timing_comparison"]["delta_ms"], 0.0)
        self.assertFalse(result["execution_authority"])
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_source_edit_and_component_mismatch_refused(self):
        result = compare_placement_executions(
            execution(), execution(placement="distributed", source="b" * 64),
            admitted_placements=("standalone", "distributed"), tolerance=tolerance())
        self.assertEqual(result["decision"], "SOURCE_EDIT")
        result = compare_placement_executions(
            execution(), execution(placement="distributed", component="other"),
            admitted_placements=("standalone", "distributed"), tolerance=tolerance())
        self.assertEqual(result["decision"], "COMPONENT_MISMATCH")

    def test_incompatible_placement_refused(self):
        result = compare_placement_executions(
            execution(), execution(placement="remote"),
            admitted_placements=("standalone", "distributed"), tolerance=tolerance())
        self.assertEqual(result["decision"], "PLACEMENT_INCOMPATIBLE")

    def test_output_and_timing_divergence_refused(self):
        result = compare_placement_executions(
            execution(), execution(placement="distributed", outputs=(1.0, 2.5)),
            admitted_placements=("standalone", "distributed"), tolerance=tolerance())
        self.assertEqual(result["decision"], "OUTPUT_DIVERGENCE")
        self.assertGreater(result["output_comparison"]["max_abs_delta"], 0.01)
        result = compare_placement_executions(
            execution(), execution(placement="distributed", timing=40.0),
            admitted_placements=("standalone", "distributed"), tolerance=tolerance())
        self.assertEqual(result["decision"], "TIMING_EXCEEDED")
        self.assertGreater(result["timing_comparison"]["delta_ms"], 1.0)
        result = compare_placement_executions(
            execution(), execution(placement="distributed", outputs=(1.0,)),
            admitted_placements=("standalone", "distributed"), tolerance=tolerance())
        self.assertEqual(result["decision"], "OUTPUT_DIVERGENCE")

    def test_invalid_records_and_tolerances_refused(self):
        for bad in ({**execution(), "schema": "zarc.placement-execution/2"},
                    {**execution(), "source_sha256": "not-a-digest"},
                    {**execution(), "outputs": [True, 2]},
                    {**execution(), "timing_ms": -1},
                    execution(placement="")):
            with self.subTest(bad=bad), self.assertRaises(EquivalenceError):
                compare_placement_executions(bad, execution(),
                                             admitted_placements=("standalone",),
                                             tolerance=tolerance())
        for bad in ({**tolerance(), "output_epsilon": -1},
                    {**tolerance(), "schema": "zarc.placement-tolerance/2"},
                    {"schema": "zarc.placement-tolerance/1"}):
            with self.subTest(bad=bad), self.assertRaises(EquivalenceError):
                compare_placement_executions(execution(), execution(),
                                             admitted_placements=("standalone",),
                                             tolerance=bad)


if __name__ == "__main__":
    unittest.main()
