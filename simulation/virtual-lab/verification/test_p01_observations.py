# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import tempfile
import unittest
from p01_observations import snapshot
class ObservationTests(unittest.TestCase):
    def test_missing_is_unknown(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); s=snapshot(p,p/"hpc")
            self.assertEqual(s["nodes"]["front"]["capture"],"MISSING")
            self.assertIsNone(s["nodes"]["front"]["last_sample"])
    def test_native_observation(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/"front.uart").write_text("ZARC-P01-NET front READY runtime=1\nZARC-P01-PLANT front adc=42 demand=1 output=0 seq=9\n")
            s=snapshot(p,p/"hpc")
            self.assertEqual(s["nodes"]["front"]["last_sample"]["adc"],42)
            self.assertTrue(s["nodes"]["front"]["ready_marker"])
if __name__=="__main__": unittest.main()
