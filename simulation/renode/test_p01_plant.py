# SPDX-License-Identifier: MIT
import tempfile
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
