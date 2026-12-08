# SPDX-License-Identifier: MIT
from pathlib import Path
import tempfile
import unittest
from p01_metrics import verify, ROLES
class NativeMetricsTests(unittest.TestCase):
    def test_require_every_role_and_budget(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for role in ROLES:
                (root/(role+".uart")).write_text(f"ZARC-P01-METRIC {role} generation=1 elapsed_ms=2 pending=0 peak=1 capacity=4 stack_free=500 refused=0 expired=0 dropped=0\n")
            self.assertEqual(len(verify(root)),4)
            p=root/"front.uart"
            p.write_text(p.read_text().replace("elapsed_ms=2","elapsed_ms=101"))
            with self.assertRaises(ValueError): verify(root)
            p.unlink()
            with self.assertRaises(ValueError): verify(root)
if __name__=="__main__": unittest.main()
