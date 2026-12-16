# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from p01_feedback import applied_voltage_uv, commit_feedback, model, start_feedback

class FeedbackTests(unittest.TestCase):
    def test_renode_millivolt_quantization(self):
        self.assertEqual(applied_voltage_uv(2480000),2480000)
        self.assertEqual(applied_voltage_uv(1679800),1679000)
        self.assertEqual(round(applied_voltage_uv(1679800)*65535/3300000),33343)
        self.assertEqual(applied_voltage_uv(3300000),3300000)
        for bad in (-1,3300001,True,1.5):
            with self.assertRaises(ValueError): applied_voltage_uv(bad)

    def test_supply_sag_and_recovery(self):
        p=model.SupplyLoad()
        self.assertEqual(p.sensor_uv,2480000)
        self.assertEqual(p.step(500),1679800)
        self.assertEqual(p.current_ma,4200)
        self.assertEqual(p.step(0),2479800)
        self.assertLess(p.charge_mams,36_000_000_000)
        with self.assertRaises(ValueError): p.step(501)

    def test_position_and_return(self):
        p=model.PositionLoad()
        self.assertEqual([p.step(500) for _ in range(5)],
                         [825000,1650000,2475000,3300000,3300000])
        self.assertEqual([p.step(0) for _ in range(5)],
                         [2475000,1650000,825000,0,0])
        with self.assertRaises(ValueError): model.PositionLoad(1001)
        with self.assertRaises(ValueError): p.step(True)

    def test_native_failure_token_rejects_capture(self):
        # The firmware writes STORAGE-FAIL and STORAGE-CLOSE-FAIL at the end of
        # the ZARC-P01-DIAG line, so a " FAIL " scan with a trailing space
        # accepted both. Each capture below carries the token only there.
        for marker in ("ZARC-P01-DIAG front STORAGE-FAIL",
                       "ZARC-P01-DIAG front STORAGE-CLOSE-FAIL",
                       "ZARC-P01-NET front FAIL init"):
            with self.subTest(marker=marker), TemporaryDirectory() as d:
                root=Path(d); start_feedback("position",root/"feedback.jsonl")
                log=root/"front.uart"
                log.write_text("ZARC-P01-PLANT front adc=0 demand=1 output=1 seq=1\n"+marker+"\n",
                               encoding="utf-8")
                with self.assertRaises(ValueError): commit_feedback(log,1)

    def test_every_retained_row_is_ordered(self):
        # The newest row agrees with the plant state, so validating rows[-1]
        # alone accepted a capture whose older row reissued a sequence.
        with TemporaryDirectory() as d:
            root=Path(d); start_feedback("position",root/"feedback.jsonl")
            log=root/"front.uart"
            log.write_text("ZARC-P01-PLANT front adc=0 demand=1 output=1 seq=2\n"
                           "ZARC-P01-PLANT front adc=0 demand=1 output=1 seq=1\n",encoding="utf-8")
            with self.assertRaises(ValueError): commit_feedback(log,1)
            log.write_text("ZARC-P01-PLANT front adc=0 demand=1 output=1 seq=1\n",encoding="utf-8")
            commit_feedback(log,1)
            self.assertEqual((root/"feedback.jsonl").read_text().count("\n"),1)

if __name__=="__main__": unittest.main()
