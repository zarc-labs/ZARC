"""Portable oracle and asset fixtures; real SUMO test requires installed tools."""
# SPDX-License-Identifier: Apache-2.0
import shutil
import unittest
import xml.etree.ElementTree as ET

from engineering.simulation.portable_bench import (
    digest, evaluate, export_usda, run_sumo_fixture, sumo_inputs,
)


def envelope():
    frames = [{"sequence": index, "logical_time_ms": (index+1)*100,
               "mode": "FUNCTIONAL_SIMULATION", "reverse_authority": False,
               "signals": [{"id": "Zarc.Bench.PlantPosition", "unit": "mm",
                            "value": (index+1)*200, "quality": "SIMULATED",
                            "logical_time_ms": (index+1)*100},
                           {"id": "Zarc.Bench.SensorSpeed", "unit": "mm/s",
                            "value": None, "quality": "UNAVAILABLE"}]}
              for index in range(2)]
    record = {"schema": "zarc.closed-loop-run/1", "frames": frames}
    return {"record": record, "record_sha256": digest(record)}


class PortableBenchTests(unittest.TestCase):
    def test_numeric_verdicts(self):
        check = {"sequence": 0, "id": "Zarc.Bench.PlantPosition", "unit": "mm",
                 "min": 190, "max": 210}
        result = evaluate(envelope(), [check])
        self.assertEqual(result["record"]["verdict"], "PASS")
        self.assertEqual(result["record_sha256"], digest(result["record"]))
        check["max"] = 195
        self.assertEqual(evaluate(envelope(), [check])["record"]["verdict"], "FAIL")
        check.update(id="Zarc.Bench.SensorSpeed", unit="mm/s")
        self.assertEqual(evaluate(envelope(), [check])["record"]["verdict"], "UNAVAILABLE")
        check["unit"] = "m/s"
        with self.assertRaises(ValueError):
            evaluate(envelope(), [check])

    def test_usda_and_digest(self):
        record = envelope()
        asset = export_usda(record)
        self.assertIn("#usda 1.0", asset)
        self.assertIn("100: (0.200000000, 0, 0)", asset)
        self.assertIn("200: (0.400000000, 0, 0)", asset)
        self.assertIn(record["record_sha256"], asset)
        record["record"]["frames"][0]["sequence"] = False
        with self.assertRaises(ValueError):
            export_usda(record)

    def test_sumo_input_inventory(self):
        inputs = sumo_inputs()
        self.assertEqual(set(inputs), {"nodes.nod.xml", "edges.edg.xml", "route.rou.xml"})
        self.assertEqual(ET.fromstring(inputs["route.rou.xml"]).find("route").get("edges"), "AB BC")
        self.assertEqual(len(ET.fromstring(inputs["nodes.nod.xml"])), 3)

    @unittest.skipUnless(shutil.which("sumo") and shutil.which("netconvert"), "SUMO tools unavailable")
    def test_native_sumo(self):
        result = run_sumo_fixture()["record"]
        self.assertEqual(result["native_execution"], "EXECUTED")
        self.assertEqual(set(result["observation"]["trips"]), {"ego"})
        self.assertEqual(result["acceptance"], "NOT RUN")


if __name__ == "__main__":
    unittest.main()
