# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import tempfile
import unittest
from p01_physical import correlate, local
class PhysicalTests(unittest.TestCase):
    def test_no_virtual_pass(self):
        with self.assertRaises(ValueError): correlate(Path("."),{}, {})
    def test_no_devices(self):
        g={"schema":"zarc.p01-selected-evidence/1","selected_verdict":"PASS_SCOPED","commit":"a"*40}
        with self.assertRaises(ValueError): correlate(Path("."),g,{"commit":"a"*40,"devices":[]})
    def test_empty_readback(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); (p/"readback").touch()
            with self.assertRaises(ValueError): local(p,"readback")
            with self.assertRaises(ValueError): local(p,"/etc/passwd")
if __name__=="__main__": unittest.main()
