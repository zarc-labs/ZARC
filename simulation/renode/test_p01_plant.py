# SPDX-License-Identifier: Apache-2.0
import json
import tempfile
from unittest.mock import patch
import unittest
from pathlib import Path
from p01_plant import P01Plant,model

class ModelTests(unittest.TestCase):
    def test_feedback_and_bounds(self):
        p=model.ThermalLoad()
        self.assertEqual([p.step(500) for _ in range(5)],[800000,1600000,2400000,3200000,3300000])
        self.assertEqual([p.step(0) for _ in range(6)],[2700000,2100000,1500000,900000,300000,0])
        with self.assertRaises(ValueError): p.step(501)
    def test_bad_initial_state(self):
        with self.assertRaises(ValueError): model.ThermalLoad(3301)
    def test_native_log_and_stale_refusal(self):
        with tempfile.TemporaryDirectory() as d:
            p=P01Plant(); p.start_plant(Path(d)/"trace")
            logs=[]
            for role in ("front","rear"):
                path=Path(d)/role
                path.write_text(f"ZARC-P01-PLANT {role} adc=0 demand=1 output=1 seq=1\n")
                logs.append(p.observe_sample(role,path,1,1))
            p.commit_grant(*logs)
            self.assertEqual(p.sensor_voltage("front"),800000)
            with self.assertRaises(ValueError): p.commit_grant(*logs)
            with self.assertRaises(ValueError): p.observe_sample("front",Path(d)/"front",1,1)

    def test_grant_host_timing_is_written_only_at_complete_boundary(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); p=P01Plant(); p.start_plant(root/"grants.jsonl")
            with patch("p01_plant.time.monotonic_ns",side_effect=[100,600]):
                p.begin_grant_timing()
                samples=[]
                for role in ("front","rear"):
                    log=root/role
                    log.write_text(f"ZARC-P01-PLANT {role} adc=0 demand=1 output=1 seq=1\n")
                    samples.append(p.observe_sample(role,log,1,1))
                p.commit_grant(*samples)
            timing=root/"grant-host-timing.json"
            self.assertFalse(timing.exists())
            with self.assertRaises(ValueError): p.finish_plant(2)
            p.finish_plant(1)
            self.assertEqual(json.loads(timing.read_text()),{
                "schema":"zarc.p01-grant-host-timing/1","clock":"HOST_MONOTONIC_NS","grant_elapsed_ns":[500]})

    def test_native_failure_token_rejects_capture(self):
        # The firmware writes STORAGE-FAIL and STORAGE-CLOSE-FAIL at the end of
        # the ZARC-P01-DIAG line, so a " FAIL " scan with a trailing space
        # accepts both. Each capture below carries the failure token only there.
        for marker in ("ZARC-P01-DIAG front STORAGE-FAIL",
                       "ZARC-P01-DIAG front STORAGE-CLOSE-FAIL",
                       "ZARC-P01-NET front FAIL init"):
            with self.subTest(marker=marker), tempfile.TemporaryDirectory() as d:
                root=Path(d); p=P01Plant(); p.start_plant(root/"trace")
                log=root/"front.uart"
                log.write_text("ZARC-P01-PLANT front adc=0 demand=1 output=1 seq=1\n"
                               +marker+"\n",encoding="utf-8")
                with self.assertRaises(ValueError): p.observe_sample("front",log,1,1)

    def test_every_retained_row_is_ordered(self):
        # The newest row matches the plant state, so checking rows[-1] alone
        # accepted a capture whose older retained row reissued a sequence.
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); p=P01Plant(); p.start_plant(root/"trace")
            log=root/"front.uart"
            log.write_text("ZARC-P01-PLANT front adc=0 demand=1 output=1 seq=2\n"
                           "ZARC-P01-PLANT front adc=0 demand=1 output=1 seq=1\n",encoding="utf-8")
            with self.assertRaises(ValueError): p.observe_sample("front",log,1,1)
            log.write_text("ZARC-P01-PLANT front adc=0 demand=1 output=1 seq=1\n"
                           "ZARC-P01-PLANT front adc=0 demand=1 output=1 seq=2\n"
                           "ZARC-P01-PLANT front adc=0 demand=1 output=1 seq=2\n",encoding="utf-8")
            with self.assertRaises(ValueError): p.observe_sample("front",log,1,1)
            log.write_text("ZARC-P01-PLANT front adc=0 demand=1 output=1 seq=4294967296\n"
                           "ZARC-P01-PLANT front adc=0 demand=1 output=1 seq=4294967297\n",
                           encoding="utf-8")
            with self.assertRaises(ValueError): p.observe_sample("front",log,1,1)
            log.write_text("ZARC-P01-PLANT front adc=0 demand=1 output=1 seq=1\n"
                           "ZARC-P01-PLANT front adc=0 demand=1 output=1 seq=2\n",encoding="utf-8")
            self.assertEqual(p.observe_sample("front",log,1,1)["seq"],2)

    def test_modified_observation_and_partial_grant_refusal(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            p=P01Plant(); p.start_plant(root/"trace")
            samples=[]
            for role in ("front","rear"):
                log=root/role
                log.write_text(f"ZARC-P01-PLANT {role} adc=0 demand=1 output=1 seq=1\n")
                samples.append(p.observe_sample(role,log,1,1))
            forged=dict(samples[0],output=0)
            with self.assertRaises(ValueError): p.commit_grant(forged,samples[1])
            with self.assertRaises(ValueError): p.commit_grant(*samples,hpc="false")
            self.assertEqual(p.step,0)
            # A failed evidence write must invalidate the campaign, not allow retry.
            (root/"trace").unlink()
            (root/"trace").mkdir()
            with self.assertRaises(OSError): p.commit_grant(*samples)
            with self.assertRaises(ValueError): p.commit_grant(*samples)
            with self.assertRaises(ValueError): p.finish_plant(1)

if __name__=="__main__":
    unittest.main()
