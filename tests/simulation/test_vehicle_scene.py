# SPDX-License-Identifier: Apache-2.0
import base64
import struct
import unittest

from engineering.simulation.provider import ROLES, VARIANTS, parse_capture
from engineering.simulation.vehicle_scene import make_scene, observation_records
from tests.simulation.test_provider import synthetic


def fixture():
    # Synthetic host-only unit-test data, never native execution evidence.
    return {"scenario":"DEMO-LIGHT-001", "source_commit":"a"*40, "manifest_sha256":"b"*64,
            "environment":"SIL", "acceptance":"NOT RUN", "limitations":["synthetic fixture"],
            "variants":{v:{"runs":{r:{role:parse_capture(synthetic(role,d),role,v)
                                      for role in ROLES} for r in ("first","second")}}
                        for v,d in VARIANTS.items()}}


class VehicleSceneTests(unittest.TestCase):
    def test_normalized_observations(self):
        rows = observation_records(fixture(), "revised", "first")
        self.assertEqual(len(rows),18)
        self.assertTrue(all(not row["reverse_authority"] and row["freshness"]=="HISTORICAL" for row in rows))
        self.assertEqual([row["value"] for row in rows if row["identifier"]=="Zarc.Bench.PwmDutyCommand"],[0,25,0])
        self.assertEqual([row["value"] for row in rows if row["identifier"]=="Vehicle.Body.Lights.Beam.Low.IsOn"],[False,True,False])
        vss = [row for row in rows if row["identifier"] == "Vehicle.Body.Lights.Beam.Low.IsOn"]
        self.assertTrue(all(row["stable_id"] == "zarc.bench.low-beam-command"
                            and row["catalog_version"] == "5.0"
                            and row["mapping_version"] == "1"
                            and row["authority"] == "READ_ONLY_PROJECTION"
                            and row["datatype"] == "boolean" and row["unit"] is None
                            for row in vss))
        with self.assertRaises(ValueError):
            observation_records(fixture(),"missing","first")

    def test_portable_scene_geometry_and_animation(self):
        data = fixture()
        scene = make_scene(data,"baseline","second")
        self.assertEqual(scene,make_scene(data,"baseline","second"))
        self.assertEqual(scene["asset"]["version"],"2.0")
        self.assertEqual(scene["extras"]["acceptance"],"NOT RUN")
        raw=base64.b64decode(scene["buffers"][0]["uri"].split(",",1)[1],validate=True)
        self.assertEqual(len(raw),scene["buffers"][0]["byteLength"])
        for view in scene["bufferViews"]:
            self.assertEqual(view["byteOffset"]%4,0)
            self.assertLessEqual(view["byteOffset"]+view["byteLength"],len(raw))
        sampler=scene["animations"][0]["samplers"][0]
        self.assertEqual(sampler["interpolation"],"STEP")
        output=scene["accessors"][sampler["output"]]
        view=scene["bufferViews"][output["bufferView"]]
        self.assertEqual(output["count"],3)
        values=struct.unpack_from("<9f",raw,view["byteOffset"])
        self.assertAlmostEqual(values[0],.03)
        self.assertAlmostEqual(values[3],.46)
        self.assertAlmostEqual(values[6],.03)
        self.assertEqual(len(scene["animations"][0]["channels"]),2)
        data["variants"]["baseline"]["runs"]["second"]["body"]["events"][1]["duty"]=25
        with self.assertRaises(ValueError):
            make_scene(data,"baseline","second")

if __name__ == "__main__":
    unittest.main()
