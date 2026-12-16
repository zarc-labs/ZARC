# SPDX-License-Identifier: Apache-2.0
import unittest
from p01_vehicle_networks import VehicleNetworks, CAN_FRONT, ETH, LIN, FLEX


def observation(tick, *, powered=True):
    return {"scope":"MODEL_ONLY","logical_ms":tick*100,
            "plant":{"speed_mm_s":1200,"soc_permille":900},
            "auxiliary_plant":{"supply_available":powered,
                               "switches":{f"switch_{i}":i==1 for i in range(1,9)},
                               "voltage_mv":{"front":12000,"rear":11900}}}


class VehicleNetworkTests(unittest.TestCase):
    def test_selected_links_and_time_quality(self):
        net = VehicleNetworks()
        first = net.advance(observation(1))
        self.assertEqual(len(first["deliveries"]),2)
        self.assertEqual(first["tsn_gate"],"SYNC_UNAVAILABLE")
        self.assertEqual(first["lin"]["status"],"received")
        self.assertEqual(first["flexray"]["status"],"VALID_LOGICAL_ONLY")
        second = net.advance(observation(2),synchronized=True)
        self.assertEqual(len(second["deliveries"]),4)
        self.assertEqual(sum(r["link"]==ETH for r in second["deliveries"]),2)

    def test_link_loss_and_recovery(self):
        net = VehicleNetworks()
        result = net.advance(observation(1),availability={CAN_FRONT:False,LIN:False,FLEX:False})
        self.assertNotIn(CAN_FRONT,{r["link"] for r in result["deliveries"]})
        self.assertEqual(result["lin"]["status"],"no_response")
        self.assertIsNone(result["flexray"]["payload"])
        recovered = net.advance(observation(2),availability={CAN_FRONT:True,LIN:True,FLEX:True})
        self.assertEqual(recovered["lin"]["status"],"received")
        self.assertEqual(recovered["flexray"]["status"],"VALID_LOGICAL_ONLY")
        self.assertEqual([r["epoch"] for r in recovered["deliveries"] if r["link"]==CAN_FRONT],[2])

    def test_unpowered_and_wrong_grant(self):
        net = VehicleNetworks()
        with self.assertRaises(ValueError):
            net.advance(observation(2))
        result = net.advance(observation(1,powered=False),synchronized=True)
        self.assertEqual(result["deliveries"],[])
        self.assertEqual(result["lin"]["status"],"no_response")
        self.assertIsNone(result["flexray"]["payload"])


if __name__ == "__main__":
    unittest.main()
