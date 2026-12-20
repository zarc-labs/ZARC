# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.simulation.calibrated_sample import calibrated_sample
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


class CalibratedSampleTests(unittest.TestCase):
    """ZARC-ADOPT-002: the calibration identity limb of the typed sample."""

    def setUp(self):
        self.record = dict(version=1,producer="A",epoch=2,generation=3,tick=4,value=10,quality=1,origin="fixture")
        self.mapping = dict(schema="zarc.signal-conversion/1",source_unit="m",target_unit="cm",
            source_scale=[1,1000],target_scale=[1,1],unit_multiplier=[100,1],
            unit_offset=[0,1],minimum=-100,maximum=100,overflow="reject")
        self.calibration = dict(record_id="CAL-BRAKE-0007",revision=3,provenance_sha256="a"*64)

    def sample(self):
        return calibrated_sample(self.record,self.mapping,source_unit="m",calibration=self.calibration)

    def test_carries_units_calibration_timestamp_and_quality(self):
        result = self.sample()
        self.assertEqual(result["schema"],"zarc.calibrated-sample/1")
        self.assertEqual(result["unit"],"cm")
        self.assertEqual(result["calibration"],self.calibration)
        observation = result["observation"]
        # Producer, epoch, logical timestamp and quality are preserved.
        self.assertEqual(observation["producer"],"A")
        self.assertEqual(observation["epoch"],2)
        self.assertEqual(observation["tick"],4)
        self.assertEqual(observation["quality"],1)
        self.assertEqual(observation["value"],1)
        self.assertEqual(result["conversion"],"EXACT")
        self.assertEqual(result["calibration_binding"],"DECLARED_IDENTITY")
        self.assertEqual(result["record_store_resolution"],"NOT RUN")
        self.assertEqual(result["acceptance"],"NOT RUN")

    def test_missing_or_malformed_calibration_identity_is_refused(self):
        for bad in (None, {}, dict(record_id="X",revision=0,provenance_sha256="a"*64),
                    dict(record_id="X",revision=1,provenance_sha256="A"*64),
                    dict(record_id="../escape",revision=1,provenance_sha256="a"*64),
                    dict(record_id="X",revision=True,provenance_sha256="a"*64),
                    dict(record_id="X",revision=1,provenance_sha256="a"*64,extra=1)):
            with self.subTest(calibration=bad), self.assertRaises(ValueError):
                calibrated_sample(self.record,self.mapping,source_unit="m",calibration=bad)

    def test_refused_calibration_never_produces_a_sample(self):
        # The identity is validated before conversion: a bad calibration cannot
        # leak a converted observation, even when the conversion itself is valid.
        with self.assertRaises(ValueError):
            calibrated_sample(self.record,self.mapping,source_unit="m",
                              calibration=dict(record_id="X",revision=-1,provenance_sha256="a"*64))

    def test_unavailable_quality_retains_calibration_identity(self):
        self.record["quality"] = 0
        result = self.sample()
        self.assertEqual(result["conversion"],"UNAVAILABLE")
        self.assertEqual(result["observation"]["value"],0)
        self.assertEqual(result["calibration"],self.calibration)

    def test_identity_is_detached_from_caller_mutation(self):
        result = self.sample()
        self.calibration["revision"] = 99
        self.assertEqual(result["calibration"]["revision"],3)

if __name__ == "__main__":
    unittest.main()
