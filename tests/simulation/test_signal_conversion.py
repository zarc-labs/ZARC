# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.simulation.signal_conversion import convert_observation


class SignalConversionTests(unittest.TestCase):
    def setUp(self):
        self.record = dict(version=1,producer="A",epoch=2,generation=3,tick=4,value=5,quality=1,origin="fixture")
        self.mapping = dict(schema="zarc.signal-conversion/1",source_unit="m",target_unit="cm",
            source_scale=[1,1000],target_scale=[1,1],unit_multiplier=[100,1],
            unit_offset=[0,1],minimum=-100,maximum=100,overflow="reject")

    def check(self):
        return convert_observation(self.record,self.mapping,source_unit="m")

    def test_signed_ties_and_metadata(self):
        for value,expected in [(5,1),(-5,-1),(4,0),(-4,0),(10,1)]:
            self.record["value"]=value
            result=self.check()
            self.assertEqual(result["observation"],dict(self.record,value=expected))
            self.assertEqual(result["unit"],"cm")
            self.assertEqual(result["scale"],[1,1])

    def test_range_and_saturation(self):
        self.record["value"]=1001
        self.assertEqual(self.check()["conversion"],"OUT_OF_RANGE")
        self.assertEqual(self.check()["observation"]["quality"],2)
        self.mapping["overflow"]="saturate"
        self.assertEqual(self.check()["observation"]["value"],100)
        self.assertEqual(self.check()["conversion"],"SATURATED")
        self.record["value"]=-1001
        self.assertEqual(self.check()["observation"]["value"],-100)

    def test_unavailable_and_invalid(self):
        for quality,status in [(0,"UNAVAILABLE"),(2,"INVALID")]:
            self.record["quality"]=quality
            result=self.check()
            self.assertEqual(result["conversion"],status)
            self.assertEqual(result["observation"],dict(self.record,value=0))

    def test_signed_limits_and_offset(self):
        self.mapping.update(source_scale=[1,1],unit_multiplier=[1,1],
                            minimum=-(1<<31),maximum=(1<<31)-1)
        for value in (-(1<<31),(1<<31)-1):
            self.record["value"]=value
            self.assertEqual(self.check()["observation"]["value"],value)
        self.mapping["unit_offset"]=[1,1]
        self.assertEqual(self.check()["conversion"],"OUT_OF_RANGE")

    def test_malformed_contract(self):
        with self.assertRaises(ValueError):
            convert_observation(self.record,self.mapping,source_unit="km")
        self.mapping["target_scale"]=[1,0]
        with self.assertRaises(ValueError):
            self.check()

if __name__ == "__main__":
    unittest.main()
