# SPDX-License-Identifier: Apache-2.0
import io
import unittest
from p01_auxiliary import OUTPUTS,SWITCHES,WINDOWS
from p01_closed_loop import Profile
from p01_power import PowerSpec,Request
from p01_vehicle_lab import VehicleLab,execute
from p01_vehicle_networks import CAN_FRONT,ETH,LIN
from test_p01_powered_vehicle import CONFIG


def stimulus(request):
    return {"request":request,"commands":{},
            "auxiliary_commands":{key:0 for key in OUTPUTS},
            "switches":{key:False for key in SWITCHES},
            "obstructions":{key:False for key in WINDOWS},
            "synchronized":True}


class VehicleLabTests(unittest.TestCase):
    def test_closed_model_grants_and_network_loss(self):
        lab=VehicleLab(Profile.from_mapping(CONFIG),PowerSpec(startup_ticks=1))
        lab.advance(**stimulus(Request.OFF))
        lab.advance(**stimulus(Request.WAKE))
        row=stimulus(Request.WAKE)
        row["auxiliary_commands"]["window_fl"]=1000
        row["availability"]={CAN_FRONT:False,LIN:False}
        result=lab.advance(**row)
        self.assertEqual(result["logical_ms"],300)
        self.assertEqual(result["vehicle"]["auxiliary_plant"]["position_permille"]["window_fl"],80)
        self.assertEqual(result["networks"]["lin"]["status"],"no_response")
        self.assertNotIn(CAN_FRONT,{item["link"] for item in result["networks"]["deliveries"]})
        self.assertEqual(sum(item["link"]==ETH for item in result["networks"]["deliveries"]),2)

    def test_atomic_grant(self):
        lab=VehicleLab(Profile.from_mapping(CONFIG))
        row=stimulus(Request.OFF)
        row["availability"]={"unknown":True}
        with self.assertRaises(ValueError):
            lab.advance(**row)
        self.assertEqual(lab.plant.vehicle.tick,0)
        self.assertEqual(lab.networks.tick,0)

    def test_replay(self):
        profile=Profile.from_mapping(CONFIG)
        rows=[stimulus("OFF")]+[stimulus("WAKE") for _ in range(10)]
        first,second=io.BytesIO(),io.BytesIO()
        self.assertEqual(execute(profile,PowerSpec(),rows,first),
                         execute(profile,PowerSpec(),rows,second))
        self.assertEqual(first.getvalue(),second.getvalue())


if __name__=="__main__":
    unittest.main()
