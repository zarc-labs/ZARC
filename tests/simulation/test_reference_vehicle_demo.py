# SPDX-License-Identifier: Apache-2.0
import unittest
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

if __name__ == "__main__":
    unittest.main()
