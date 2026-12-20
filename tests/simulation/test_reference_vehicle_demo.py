# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.simulation.closed_loop_scenario import SCHEMA
from engineering.simulation.fault_case_matrix import (CONTAINMENT, PHASES,
                                                     FaultCase, FaultCaseMatrix,
                                                     sensor_unavailability_containment)
from engineering.simulation.reference_vehicle_demo import build_demo, run_demo
from engineering.simulation.reference_topology import fingerprint


class WholeVehicleTests(unittest.TestCase):
    def setUp(self):
        self.result = run_demo()
        self.record = self.result["record"]
        self.frames = self.record["graph_run"]["record"]["frames"]
        self.outputs = [f["outputs"] for f in self.frames]

    def test_inventory_and_reproducibility(self):
        topology, _, campaign, artifacts, models = build_demo()
        roles = {e["id"] for e in topology["ecus"]}
        self.assertEqual(len(roles),21)
        self.assertEqual(roles,set(models))
        self.assertEqual(roles,set(artifacts))
        self.assertEqual(len(topology["networks"]),5)
        self.assertEqual(len(topology["routes"]),39)
        self.assertEqual(len(campaign["graph"]["connections"]),42)
        self.assertEqual(len(self.frames),24)
        self.assertTrue(all(set(f["outputs"])==roles for f in self.frames))
        self.assertEqual(self.result,run_demo())
        self.assertEqual(self.result["record_sha256"],fingerprint(self.record))
        self.assertEqual(self.record["functional_execution"],"COMPLETED")
        for key in ("native_execution","wire_execution","physical_correlation","acceptance"):
            self.assertEqual(self.record[key],"NOT RUN")

    def test_motion_braking_and_sensor_unavailability(self):
        self.assertGreater(self.outputs[4]["motor"]["speed"],0)
        self.assertTrue(all(self.outputs[n]["vcu"]["drive"]==0 for n in range(7,11)))
        self.assertEqual(self.outputs[7]["diagnostic"]["faults"],1)
        self.assertLess(self.outputs[13]["motor"]["speed"],self.outputs[10]["motor"]["speed"])
        self.assertEqual(self.outputs[14]["motor"]["speed"],0)
        self.assertEqual(self.outputs[13]["zone_rl"]["brake_lamp"],1)

    def test_lighting_observation_and_health_recovery(self):
        self.assertEqual(self.outputs[4]["zone_fr"]["lamp"],1)
        self.assertEqual(self.outputs[4]["zone_rr"]["lamp"],1)
        self.assertEqual(self.outputs[6]["observer"]["lamp"],1)
        self.assertEqual(self.outputs[19]["observer"]["lamp"],0)
        self.assertEqual(self.outputs[13]["diagnostic"]["faults"],1)
        self.assertEqual(self.outputs[16]["diagnostic"]["faults"],0)
        self.assertFalse(self.record["reverse_authority"])

    def test_charging_after_stopping(self):
        self.assertGreater(self.outputs[23]["bms"]["soc"],self.outputs[16]["bms"]["soc"])
        self.assertTrue(all(self.outputs[n]["motor"]["speed"]==0 for n in range(16,24)))
        self.assertTrue(all(self.outputs[n]["vcu"]["drive"]==0 for n in range(17,24)))
        self.assertEqual(self.outputs[17]["charger"]["charge"],10)

    def test_obstacle_thermal_and_hmi(self):
        self.assertEqual(self.outputs[4]["adas"]["limit"],500)
        self.assertEqual(self.outputs[5]["vcu"]["drive"],0)
        self.assertGreater(self.outputs[2]["thermal"]["temp"],20)
        self.assertEqual(self.outputs[6]["observer"]["angle"],12)
        self.assertEqual(self.outputs[6]["observer"]["media"],2)


class FaultCaseMatrixTests(unittest.TestCase):
    """ZARC-ADOPT-050: benign startup/operation/shutdown fault allocation."""

    def matrix(self):
        return FaultCaseMatrix((
            FaultCase("STARTUP", "readiness-unavailable", "UNAVAILABLE", True),
            FaultCase("OPERATION", "sensor-unavailable", "ZERO_DRIVE", True),
            FaultCase("OPERATION", "deadline-expiry", "TIMEOUT", True),
            FaultCase("SHUTDOWN", "reclaim-unconfirmed", "REVIEW_REQUIRED", False),
        ))

    def test_allocates_a_benign_case_for_every_lifecycle_phase(self):
        matrix = self.matrix()
        phases = {case.phase for case in matrix.cases()}
        self.assertEqual(phases, set(PHASES))
        self.assertTrue(all(case.expected_outcome in CONTAINMENT for case in matrix.cases()))
        # The allocation is a benign declaration, never an acceptance or a HIL run.

    def test_a_phase_without_a_case_is_refused(self):
        with self.assertRaises(ValueError):
            FaultCaseMatrix((FaultCase("STARTUP", "a", "UNAVAILABLE", True),
                             FaultCase("OPERATION", "b", "ZERO_DRIVE", True)))

    def test_unbounded_expected_outcome_is_never_benign(self):
        with self.assertRaises(ValueError):
            FaultCase("OPERATION", "x", "LOSS_OF_CONTROL", True)
        with self.assertRaises(ValueError):
            FaultCase("OPERATION", "x", "ACCEPTED", True)

    def test_verification_realises_only_exact_containment_matches(self):
        matrix = self.matrix()
        observations = {("STARTUP", "readiness-unavailable"): "UNAVAILABLE",
                        ("OPERATION", "sensor-unavailable"): "ZERO_DRIVE",
                        ("OPERATION", "deadline-expiry"): "TIMEOUT",
                        ("SHUTDOWN", "reclaim-unconfirmed"): "REVIEW_REQUIRED"}
        result = matrix.verify(observations)
        self.assertEqual(result["result"], "REALIZED")
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(result["hardware_in_the_loop"], "NOT RUN")

    def test_missing_and_unexpected_observations_are_gaps_not_passes(self):
        matrix = self.matrix()
        # The shutdown case has no observation and the startup case is unbounded.
        observations = {("OPERATION", "sensor-unavailable"): "ZERO_DRIVE",
                        ("OPERATION", "deadline-expiry"): "TIMEOUT",
                        ("STARTUP", "readiness-unavailable"): "UNBOUNDED"}
        result = matrix.verify(observations)
        self.assertEqual(result["result"], "GAP")
        by_case = {(row["phase"], row["fault_id"]): row["status"] for row in result["cases"]}
        self.assertEqual(by_case[("SHUTDOWN", "reclaim-unconfirmed")], "MISSING")
        self.assertEqual(by_case[("STARTUP", "readiness-unavailable")], "UNBOUNDED")

    def test_operation_case_is_grounded_in_the_functional_fixture(self):
        # The allocated OPERATION sensor-unavailability expectation is realised by
        # the real closed-loop functional fixture, not a synthetic observation map.
        scenario = {"schema": SCHEMA, "seed": 42, "steps": 4,
                    "initial_speed_mm_s": 1000, "targets_mm_s": [3000, 3000, 3000, 0],
                    "sensor_unavailable_steps": [1]}
        self.assertEqual(sensor_unavailability_containment(scenario), "ZERO_DRIVE")

    def test_unexercised_sensor_fault_is_not_reported_as_containment(self):
        # A scenario that never exercises the fault realises no containment, which
        # is surfaced as NOT_DEMONSTRATED rather than passed as ZERO_DRIVE.
        scenario = {"schema": SCHEMA, "seed": 42, "steps": 2,
                    "initial_speed_mm_s": 1000, "targets_mm_s": [3000, 3000],
                    "sensor_unavailable_steps": []}
        self.assertEqual(sensor_unavailability_containment(scenario), "NOT_DEMONSTRATED")


if __name__ == "__main__":
    unittest.main()
