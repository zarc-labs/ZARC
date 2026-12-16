# SPDX-License-Identifier: Apache-2.0
import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location("p01_oracle",Path(__file__).with_name("verify_p01_hpc.py"))
oracle=importlib.util.module_from_spec(spec)
spec.loader.exec_module(oracle)

def sample():
    return ["ZARC-P01-HPC READY runtime=1 zones=2"]+[
        f"ZARC-P01-HPC {role} STATE {value} seq={i} delivered={i}"
        for role in ("front","rear") for i,value in enumerate((0,1,0),1)]

class GuestOracle(unittest.TestCase):
    def test_complete(self):
        oracle.verify("\n".join(sample()))
    def test_missing_zone(self):
        with self.assertRaises(ValueError): oracle.verify("\n".join(sample()[:4]))
    def test_failure_marker(self):
        with self.assertRaises(ValueError): oracle.verify("\n".join(sample()+["ZARC-P01-HPC FAIL"]))
    def test_replay(self):
        rows=sample()
        rows[-1]=rows[-1].replace("seq=3","seq=2")
        with self.assertRaises(ValueError): oracle.verify("\n".join(rows))
    def test_duplicate_boot(self):
        with self.assertRaises(ValueError): oracle.verify("\n".join(sample()+sample()[:1]))
    def test_wrong_state(self):
        rows=sample()
        rows[-1]=rows[-1].replace("STATE 0","STATE 1")
        with self.assertRaises(ValueError): oracle.verify("\n".join(rows))

if __name__=="__main__":
    unittest.main()
